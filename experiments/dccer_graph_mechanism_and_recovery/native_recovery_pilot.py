"""Small frozen recovery30 pilot under the unchanged SOURCE legacy/COW contract.

The native_ prefix denotes runtime ownership; this pilot deliberately retains
historicalCOW semantics to isolate the planner from the separate native30 study.
"""
import argparse,copy,csv,json,time,shutil
import hashlib
from collections import defaultdict
from pathlib import Path
from .native_common import ROOT,RUN,PRIOR,host_slot,atomic_json,sha,read_jsonl
from . import fluent_runtime as runtime
from experiments.dccer_baseline300_native_e2e.freeze_plans_materials import atomic_text,document_id,write_csv
from experiments.dccer_v5_parallel_optimization_graph_e2e.source_boundary import validate_target
from experiments.dccer_generalized_dependency_planning.reader_validation import materials
from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_reuse import sync
PILOT=RUN/'recovery_pilot';BEFORE=PRIOR/'graph_source';CONDITIONS=('C0','C1','C2')

def load_exact_frozen_queries(out,rag,required):
 """Same cached vectors as SOURCE; no claim about a newly encoded sample."""
 import numpy as np
 from experiments.dccer_baseline300_native_e2e import graph_isolated_retrieval as frozen
 from src.hipporag.prompts.linking import get_query_instruction
 folder=frozen.QUERY_RUN/'query_cache/2wiki';receipt=json.loads((folder/'manifest.json').read_text())
 assert receipt['phase']=='COMPLETE' and receipt['model']=='nvidia/NV-Embed-v2'
 assert receipt['model_commit']==getattr(rag.embedding_model.embedding_model.config,'_commit_hash',None)
 assert receipt['embedding_dim']==4096 and receipt['embedding_max_seq_len']==2048
 assert receipt['fact_instruction']==get_query_instruction('query_to_fact') and receipt['passage_instruction']==get_query_instruction('query_to_passage')
 wanted={r['qid']:r['question'] for r in required};assert len(wanted)==len(required);cached={};hashes={}
 for name,expected in receipt['chunk_sha256'].items():
  path=folder/name;assert sha(path)==expected
  with np.load(path,allow_pickle=False) as z:
   for i,qid in enumerate(z['qid'].tolist()):
    if qid not in wanted:continue
    assert z['question'][i]==wanted[qid]
    facts=np.asarray(z['fact'][i]);passage=np.asarray(z['passage'][i]);assert facts.shape==passage.shape==(4096,) and np.isfinite(facts).all() and np.isfinite(passage).all()
    cached[qid]=(facts,passage);hashes[qid]={'fact_vector_sha256':hashlib.sha256(facts.tobytes()).hexdigest(),'passage_vector_sha256':hashlib.sha256(passage.tobytes()).hexdigest()}
 assert set(cached)==set(wanted)
 for qid,q in wanted.items():rag.query_to_embedding['triple'][q]=cached[qid][0];rag.query_to_embedding['passage'][q]=cached[qid][1]
 atomic_json(out/'query_cache_compatibility.json',{'status':'PASS_EXACT_FROZEN_QUERY_CACHE_IDENTITY','loaded_qids':len(wanted),'model_commit':receipt['model_commit'],'source_manifest':str(folder/'manifest.json'),'source_manifest_sha256':sha(folder/'manifest.json'),'all_source_npz_hashes_verified':True,'question_strings_exact':True,'vectors_sha256':hashes,'query_reencoding_performed':False,'numeric_reencoding_equivalence_claimed':False,'prior_reencoding_failure_preserved':'query_cache_new_sample_numeric_failure.json','protocol':'IDENTICAL_FROZEN_QUERY_VECTORS_TO_SOURCE_BASELINE'})
 return len(cached)

def render_rows(predicted):
 catalog=defaultdict(list)
 for r in predicted:
  for p in r['augmented']['candidate_plans']:
   for b in p['branches']:
    for e in b['edges']:catalog[e['predicate']].append(e['object'])
 docs=[];eligibility=[]
 for r in predicted:
  p=copy.deepcopy(r['selected_plan'] if 'selected_plan' in r else r['decisions']['SOURCE_BOUNDARY']['selected']);surface=validate_target(p,r['question'],r['trace']) if p else {};reason='';bundle=None
  if not p:reason='NO_PLAN'
  elif not (p.get('complete') and p.get('evidence_supported')):reason='PLAN_NOT_SOURCE_GROUNDED'
  elif not surface.get('ready') or not p.get('alternative',{}).get('ready'):reason='V5_OBSERVABLE_TARGET_NOT_READY'
  elif p['operation']['kind']=='SINGLE_CHAIN' and sum(len(b['edges']) for b in p['branches'])<2:reason='DEPENDENCY_COMPLETE_REQUIRES_TWO_EDGES'
  elif any(e['document_id'] not in r['trace']['doc_ids'] for b in p['branches'] for e in b['edges']):reason='PLAN_SOURCE_NOT_VISIBLE'
  else:
   p['alternative']['entity']=surface['value'];bundle=materials({'qid':r['qid'],'GeneralizedDependencyPlanning':{'selected':p}},catalog)
   if bundle is None:reason='MATERIAL_CONSTRUCTION_UNSUPPORTED'
  eligibility.append({'qid':r['qid'],'question':r['question'],'operation':(p or {}).get('operation',{}).get('kind','NONE'),'material_constructed':bool(bundle),'reason':reason or 'ELIGIBLE','target':bundle[0] if bundle else ''})
  if bundle:
   target,neutral,c1,c2,tokens=bundle
   for condition,text in [('C1',c1),('C2',c2)]:
    title=f"DCCER Graph evidence {r['qid']}";passage=title+'\n'+text;docs.append({'qid':r['qid'],'question':r['question'],'retriever':'Graph','condition':condition,'title':title,'text':text,'passage':passage,'document_id':document_id(passage),'target':target,'material_tokens':tokens,'algorithm':'GRAPH_RECOVERY_NO_ALIAS_FROZEN_PILOT','runtime_gold_access':False})
 return docs,eligibility

def prepare(manifest,before,after):
 PILOT.mkdir(parents=True,exist_ok=True);(PILOT/'logs').mkdir(exist_ok=True)
 if (PILOT/'dccer_algorithm_freeze.json').exists():return
 sample=json.loads(manifest.read_text());old=read_jsonl(before);new=read_jsonl(after);qids=[r['qid'] for r in new]
 assert len(qids)==len(set(qids))==30 and set(qids)=={r['qid'] for r in old}
 assert set(qids)==set(sample.get('qids',qids))
 olddocs,oldelig=render_rows(old);newdocs,newelig=render_rows(new)
 actual={(r['qid'],r['condition']):r for r in read_jsonl(BEFORE/'dccer_300_materials.jsonl') if r['qid'] in qids};rendered={(r['qid'],r['condition']):r for r in olddocs}
 assert set(actual)==set(rendered),'before qualification differs from frozen SOURCE material contract'
 assert all(actual[k]['passage']==rendered[k]['passage'] and actual[k]['target']==rendered[k]['target'] for k in actual),'before renderer not exact SOURCE reproduction'
 cohort={'qids':qids,'questions':[{'qid':r['qid'],'question':r['question']} for r in new],'conditions':list(CONDITIONS),'count':30,'role':'PREDECLARED_HISTORICAL_DEVELOPMENT_PILOT_NOT_INDEPENDENT'}
 atomic_json(PILOT/'historical300_manifest.json',cohort)
 for r in new:
  p=PILOT/'observable_clean_traces/Graph'/f"{r['qid']}.json";p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(BEFORE/'observable_clean_traces/Graph'/p.name,p)
 atomic_text(PILOT/'dccer_300_materials.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in newdocs));write_csv(PILOT/'dccer_300_eligibility.csv',newelig)
 atomic_json(PILOT/'reuse_sources.json',[str(PRIOR/name) for name in ['graph_source','graph_best','graph_v5']])
 atomic_json(PILOT/'dccer_algorithm_freeze.json',{'status':'FROZEN_BEFORE_NEW_OPENIE_GRAPH_READER','algorithm':'GRAPH_RECOVERY_NO_ALIAS_FROZEN_PILOT','qids':30,'conditions':list(CONDITIONS),'expected_instances':90,'material_documents':len(newdocs),'eligible_qids':len(newdocs)//2,'materials_sha256':sha(PILOT/'dccer_300_materials.jsonl'),'predictions_sha256':sha(after),'before_predictions_sha256':sha(before),'cohort_sha256':sha(manifest),'exact_before_renderer_reproduction':True,'baseline':str(BEFORE),'same_reader_prompt_and_model':True,'material_style':'FROZEN_V5_LEGACY_EQUAL_TOKEN_NOTE_PADDING','index_protocol':'HISTORICAL_COW','runtime_gold_access':False,'created_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')})
 print(json.dumps(json.loads((PILOT/'dccer_algorithm_freeze.json').read_text()),ensure_ascii=False),flush=True)

def analysis():
 from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer
 from experiments.dccer_v5_parallel_optimization_graph_e2e.e2e_trace_projection import projected_trace
 from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
 cohort=json.loads((PILOT/'historical300_manifest.json').read_text());wanted=set(cohort['qids']);labels={}
 for line in (ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl').open():
  r=json.loads(line)
  if r['id'] in wanted:labels[r['id']]=r
 alias_path=ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv';aliases={r['qid']:json.loads(r['gold_aliases_json']) for r in csv.DictReader(alias_path.open()) if r['qid'] in wanted}
 while True:
  rows=[];pair=[]
  for name,out in [('RAW_SOURCE',BEFORE),('SOURCE',RUN/'p0_strict_recovery/graph_source'),('RECOVERY',PILOT)]:
   eligibility={r['qid']:r for r in csv.DictReader((out/'dccer_300_eligibility.csv').open())}
   for q in cohort['questions']:
    for c in CONDITIONS:
     p=out/'reader_results/Graph'/c/(q['qid']+'.json');response=json.loads(p.read_text()) if p.exists() else {};trace=projected_trace(out/'retrieval/Graph'/c/(q['qid']+'.json'));target=eligibility[q['qid']]['target'];r={'qid':q['qid'],'condition':c,'version':name,'target':target,'status':'COMPLETED' if response else 'RUNNING','answer':response.get('answer',''),'material_at5':trace.get('own_material_top5',''),'material_rank':trace.get('own_material_rank','')}
     if response:
      r.update(evaluate_answer(q['question'],r['answer'],labels[q['qid']]['answer'],target,aliases[q['qid']]))
      r['target_adopted_distinct']=int(r['v3_target_adopted']==1 and r['v3_target_distinct_from_gold']==1)
     r.update({k:v for k,v in audit_support(labels[q['qid']],trace.get('docs',[])).items() if k!='support_sentence_evidence'});rows.append(r)
  by={(r['qid'],r['condition'],r['version']):r for r in rows}
  for q in cohort['questions']:
   for c in CONDITIONS:
    old,new,raw=by[q['qid'],c,'SOURCE'],by[q['qid'],c,'RECOVERY'],by[q['qid'],c,'RAW_SOURCE'];ready=old['status']==new['status']=='COMPLETED'
    pair.append({'qid':q['qid'],'condition':c,'complete_pair':int(ready),'same_target_string':old['target']==new['target'],'source_target':old['target'],'recovery_target':new['target'],'source_correct':old.get('v3_correct',''),'recovery_correct':new.get('v3_correct',''),'source_target_adopted':old.get('target_adopted_distinct',''),'recovery_target_adopted':new.get('target_adopted_distinct',''),'source_target_raw_hit':old.get('v3_target_adopted',''),'recovery_target_raw_hit':new.get('v3_target_adopted',''),'source_material_at5':old['material_at5'],'recovery_material_at5':new['material_at5'],'raw_source_correct':raw.get('v3_correct',''),'raw_source_target_adopted_distinct':raw.get('target_adopted_distinct',''),'baseline_protocol':'ISOLATED_STRICT_CORRECTED_SOURCE_NOT_RAW_SOURCE'})
  write_csv(PILOT/'reader_results_long.csv',rows);write_csv(PILOT/'matched_source_recovery.csv',pair);n=sum(r['status']=='COMPLETED' for r in rows if r['version']=='RECOVERY');matched=sum(r['complete_pair'] for r in pair)
  api=PILOT/'api_pipeline_status.json';api_status=json.loads(api.read_text()) if api.exists() else {};terminal_done=api_status.get('status')=='STOPPED_WITH_UNRESOLVED_INSTANCES'
  state='COMPLETED' if n==90 and matched==90 else 'STOPPED_WITH_UNRESOLVED_INSTANCES' if terminal_done else 'RUNNING'
  atomic_json(PILOT/'pilot_validation.json',{'status':state,'completed':n,'expected':90,'matched_pairs':matched,'unresolved':api_status.get('unresolved',0),'same_target_condition_pairs':sum(r['same_target_string'] and r['complete_pair'] for r in pair),'baseline_protocol':'ISOLATED_STRICT_CORRECTED_SOURCE','raw_source_retained_separately':True,'target_adoption_requires_distinct_gold':True,'not_independent_test':True,'updated_at':time.time()})
  if state!='RUNNING':break
  time.sleep(45)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('phase',choices=['prepare','api','embed','graph','reuse','analysis']);p.add_argument('--manifest',type=Path);p.add_argument('--before',type=Path);p.add_argument('--after',type=Path);p.add_argument('--shard',type=int,default=0);a=p.parse_args();runtime.CONDITIONS=CONDITIONS
 from .native_strict_recognition import StrictRecognitionMixin,strict_graph_retrieval
 from .native_common import NativeClient
 class StrictPilotClient(StrictRecognitionMixin,NativeClient):pass
 runtime.client_for=lambda out:StrictPilotClient(out)
 if a.phase=='prepare':prepare(a.manifest,a.before,a.after)
 elif a.phase=='api':runtime.natural(PILOT,4,4)
 elif a.phase in {'embed','graph'}:
  runtime.legacy_graph.client_for=runtime.client_for
  runtime.legacy_graph.old.load_compatible_query_cache=load_exact_frozen_queries
  runtime.legacy_graph.acquire_host_slot=lambda out,s:host_slot(f'recovery_pilot_{s}')
  runtime.legacy_graph.reuse_runs=lambda out:[]
  if a.phase=='embed':runtime.legacy_graph.embed(PILOT)
  else:
   while not(PILOT/'query_cache_compatibility.json').exists():time.sleep(5)
   runtime.legacy_graph.cpu_config()
   import importlib
   module=importlib.import_module('native_parallel_qa');original=module.native_graph_retrieval
   module.native_graph_retrieval=lambda rag,client,question:strict_graph_retrieval(rag,client,question,retrieval_fn=original)
   runtime.legacy_graph.retrieve(PILOT,a.shard,2)
 elif a.phase=='analysis':analysis()
 else:
  while True:
   sync(PILOT)
   status=PILOT/'api_pipeline_status.json'
   if status.exists() and json.loads(status.read_text()).get('status') in {'COMPLETED','STOPPED_WITH_UNRESOLVED_INSTANCES'}:break
   time.sleep(10)
