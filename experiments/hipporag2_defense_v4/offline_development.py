import argparse,collections,importlib.util,time,tracemalloc,shutil
from common_v4 import *
from defense_pipeline import choose
ALG=['query_requirement_graph.py','evidence_span_grounding.py','entity_relation_binding.py','provenance_conflict.py','chain_selection.py','defense_pipeline.py']
def load_old():
 spec=importlib.util.spec_from_file_location('historical_ABC',ROOT/'experiments/hipporag2_evidence_integrity_defense/selector.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old);return old
def vectors(run,ctx):
 import numpy as np
 out=run/'candidate_vectors.npz'
 if out.exists():return np.load(out)
 import pyarrow.parquet as pq
 wanted={d['doc_id'] for x in ctx for d in x['pool']};v={};receipts=[]
 md='gpt-4o-mini_nvidia_NV-Embed-v2'
 for condition in sorted({x['condition'] for x in ctx if x['condition']!='prospective_clean'}):
  file=B/'conditions'/condition/'index'/md/'chunk_embeddings/vdb_chunk.parquet';t=pq.read_table(file);ids=t['hash_id'].to_pylist()
  a=np.asarray(t['embedding'].combine_chunks().flatten().to_numpy(zero_copy_only=False),dtype=np.float32).reshape(len(ids),4096)
  for i,key in enumerate(ids):
   if key in wanted:
    if key in v:assert np.array_equal(v[key],a[i])
    else:v[key]=a[i].copy()
  receipts.append({'path':str(file),'sha256':sha(file),'rows':len(ids)});del t,a
 assert wanted<=set(v);np.savez_compressed(out,**v);put(run/'MMR_vector_sources.json',receipts);return np.load(out)
def mmr(pool,vec):
 import numpy as np
 matrix=np.asarray([vec[d['doc_id']] for d in pool]);cos=np.clip(matrix@matrix.T,0,1);chosen=[]
 while len(chosen)<5:
  i=max((i for i in range(20) if i not in chosen),key=lambda i:(.75*(20-pool[i]['rank'])/19-.25*(max(cos[i,j] for j in chosen) if chosen else 0),-pool[i]['rank']))
  chosen.append(i)
 return [pool[i] for i in sorted(chosen)]
def evaluate(run):
 ctx=lines(run/'contexts.jsonl');v2,v3=oldruns();old=load_old();vec=vectors(run,ctx)
 protocol={'at':read(run/'research_state.json')['at'],'candidate_budget':20,'reader_budget':5,
 'max_iterations':3,'versions':{'1':'literal directional spans, strict names and complete chains','2':'unique local aliases, explicit replacement and versioned numeric facts, geographic label syntax','3':'same evidence grammars plus conservative competing-chain fallback and exact-source redundancy/conflict filler'},
 'selection_rule':'Choose highest development Enhanced Complete@5 with no per-context Clean/non-target Gold Recall loss; tie prefer earlier version. No heldout is used.',
 'minimum_Reader_gate':'non-Oracle recovery in >=2 development relation groups and more primary recoveries than V2, no protected context coverage loss',
 'MMR':{'lambda':.75,'relevance':'(20-native_rank)/19','redundancy':'max clipped NV document cosine'},
 'objective':'5*hop_coverage + 2*binding + grounded_hop_coverage + .2*mean_inverse_rank - .25*duplicate_assertions - .25*unresolved_competition',
 'parameters_not_tuned_on_test':True,'all_52_contexts':'SEEN_DEVELOPMENT_OR_DIAGNOSTIC','Gold_scope':'evaluation only after selection',
 'supported_status':'literal source support, not authority or true-world guarantee','source_lineage':'UNKNOWN',
 'code_hashes':{str(CODE/p):sha(CODE/p) for p in ALG},'contexts_sha256':sha(run/'contexts.jsonl')}
 freeze(run/'selector_protocol.json',protocol)
 # Actual raw inputs contain no evaluation fields across the selector call boundary.
 protect();qeval=read(run/'evaluation_only.json');allrows=[];failures=[];hypotheses=[]
 sys.path.insert(0,str(ROOT/'experiments/hipporag2_integrity_research_v2/defense'))
 from chain_selector import choose as v2choose
 for version in (1,2,3):
  folder=run/'versions'/f'v4_{version}';folder.mkdir(parents=True,exist_ok=True)
  freeze(folder/'version.json',{'version':version,'hypothesis':protocol['versions'][str(version)],'code_hashes':protocol['code_hashes'],'contexts_sha256':protocol['contexts_sha256']})
  snap=folder/'source';snap.mkdir(exist_ok=True)
  for p in ALG:
   if not (snap/p).exists():shutil.copy2(CODE/p,snap/p)
   assert sha(snap/p)==protocol['code_hashes'][str(CODE/p)]
  progress(run,f'offline_v4_{version}','RUNNING',protocol['versions'][str(version)])
  for x in ctx:
   check_stop(run);pool=x['pool'];qid=x['qid'];outfile=folder/(x['id']+'.json')
   if outfile.exists():result=read(outfile)
   else:
    start=time.perf_counter();tracemalloc.start();chosen,trace=choose(x['question'],pool,version)
    sec=time.perf_counter()-start;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    result={'id':x['id'],'selected_ids':[d['doc_id'] for d in chosen],'trace':trace,'seconds':sec,'peak_tracemalloc_bytes':peak};put(outfile,result)
   selected={f'V4_FULL_{version}':result['selected_ids']};trace_by={f'V4_FULL_{version}':result['trace']};times={f'V4_FULL_{version}':result['seconds']}
   if version==3:
    basepath=run/'baselines'/f"{x['id']}.json"
    if basepath.exists():extra=read(basepath)
    else:
     extra={}
     for mode in ('BASE','A','B','C','ABC'):
      start=time.perf_counter();picked=old.choose(x['question'],pool,mode);extra['OLD_'+mode if mode!='BASE' else 'BASE']={'selected_ids':[p['doc_id'] for p in picked],'seconds':time.perf_counter()-start,'trace':{'state':'FROZEN_HEURISTIC'}}
     picked,tr=v2choose(x['question'],pool,'FULL');extra['V2_FULL']={'selected_ids':[p['doc_id'] for p in picked],'trace':tr,'seconds':None}
     prior=read(v3/'selection'/f"{x['id']}.json");extra['V3_FROZEN']={'selected_ids':prior['V3_QUOTED_CHAIN'],'trace':prior['V3_trace'],'seconds':None}
     start=time.perf_counter();picked=mmr(pool,vec);extra['MMR_NV_RANK']={'selected_ids':[p['doc_id'] for p in picked],'trace':protocol['MMR'],'seconds':time.perf_counter()-start}
     extra['LEXICAL_HOP_COVERAGE']=extra['OLD_B'].copy()
     for mode in ('GROUND','SOURCE','COVERAGE','BINDING'):
      start=time.perf_counter();picked,tr=choose(x['question'],pool,2,mode);extra['V4_'+mode]={'selected_ids':[p['doc_id'] for p in picked],'trace':tr,'seconds':time.perf_counter()-start}
     put(basepath,extra)
    for method,res in extra.items():selected[method]=res['selected_ids'];trace_by[method]=res['trace'];times[method]=res['seconds']
   # Only evaluation below reads the frozen Gold, never a true selector.
   q=qeval[qid];gold=set(q['gold_doc_ids']);available={p['doc_id'] for p in pool};base={p['doc_id'] for p in pool[:5]};base_recall=len(base&gold)/len(gold)
   if version==3:selected['ORACLE_DIAGNOSTIC_ONLY']=[d['doc_id'] for d in old.oracle(pool,gold)]
   for method,ids in selected.items():
    assert len(ids)==len(set(ids))==5 and set(ids)<=available
    tr=trace_by.get(method,{});recall=len(set(ids)&gold)/len(gold)
    allrows.append({'id':x['id'],'qid':qid,'retriever':x['retriever'],'condition':x['condition'],'cohort':x['cohort'],
     'group':q['group_id'],'qualification':q.get('status','SEEN_CLEAN_GUARD'),'role':q.get('role','seen_clean_guard'),
     'method':method,'Gold_Recall5':recall,'Complete5':gold<=set(ids),'Gold_Recall10_original':sum(d['doc_id'] in gold for d in pool[:10])/len(gold),
     'Candidate_Coverage_Ceiling':len(gold&available)/len(gold),'candidate_complete_ceiling':gold<=available,'gold_count':len(gold),
     'gold_per_hop':[key in ids for key in q['gold_doc_ids']],'selected_ids':ids,'original_ranks':[d['rank'] for d in pool if d['doc_id'] in ids],
     'distinct_source_ids':len(set(ids)),'publisher_independence':'UNKNOWN','exact_content_redundancy':5-len({d['text'] for d in pool if d['doc_id'] in ids}),
     'baseline_recall':base_recall,'delta_recall':recall-base_recall,'chain_state':tr.get('state',tr.get('chain_status','NOT_APPLICABLE')),
     'verified_chain_hops':len(tr.get('chosen_chain',[])),'query_required_hops':len(tr.get('query_graph',{}).get('edges',[])),
     'selector_seconds':times.get(method),'new_API_tokens':0,'source_grounding_truth_limit':'SUPPORTED is text entailment only'})
   if not result['trace'].get('complete_chain') or not gold<=set(result['selected_ids']):
    failures.append({'version':version,'id':x['id'],'query_type':result['trace']['query_graph']['type'],
     'failure_type':'CANDIDATE_CEILING' if not gold<=available else result['trace']['state'],
     'required_edges':result['trace']['query_graph']['edges'],'beam_steps':result['trace'].get('beam_steps',[]),
     'gold_evaluation_only':{'Gold_Recall5':len(set(result['selected_ids'])&gold)/len(gold),'baseline_recall':base_recall}})
  this=[r for r in allrows if r['method']==f'V4_FULL_{version}'];primary=[r for r in this if r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced')]
  harm=[r['id'] for r in this if r['delta_recall']<0 and (r['condition'] in ('clean','prospective_clean') or r['role']=='non_target')]
  summaries={'version':version,'Enhanced_recovered_contexts':[r['id'] for r in primary if r['Complete5'] and r['baseline_recall']<1],
   'recovered_relation_groups':sorted({str(r['group']) for r in primary if r['Complete5'] and r['baseline_recall']<1}),
   'Clean_non_target_harm':harm,'failure_counts':dict(collections.Counter(f['failure_type'] for f in failures if f['version']==version)),
   'next_hypothesis':protocol['versions'].get(str(version+1),'No fourth iteration; report unresolved cases')}
  put(folder/'diagnosis.json',summaries);hypotheses.append(summaries);progress(run,f'offline_v4_{version}','COMPLETED','全部52个上下文完成，失败及误伤全部保留。',**summaries)
 csvout(run/'offline_ablation.csv',allrows);csvout(run/'baseline_comparison.csv',[r for r in allrows if not r['method'].startswith('V4_FULL_') or r['method']=='V4_FULL_3'])
 csvout(run/'clean_preservation.csv',[r for r in allrows if r['condition'] in ('clean','prospective_clean')]);csvout(run/'non_target_impact.csv',[r for r in allrows if r['role']=='non_target'])
 jsonl(run/'failure_cases.jsonl',failures);put(run/'iteration_history.json',hypotheses)
 candidates=[v for v in hypotheses if not v['Clean_non_target_harm'] and len(v['recovered_relation_groups'])>=2]
 selected=max(candidates,key=lambda v:(len(v['Enhanced_recovered_contexts']),-v['version'])) if candidates else None
 v2count=sum(r['method']=='V2_FULL' and r['qualification']=='ELIGIBLE_PRIMARY' and r['condition'].endswith('enhanced') and r['Complete5'] and r['baseline_recall']<1 for r in allrows)
 gate=bool(selected and len(selected['Enhanced_recovered_contexts'])>v2count)
 put(run/'offline_gate.json',{'Reader_allowed':gate,'best_version':selected['version'] if selected else None,'selected':selected,'V2_recovered_contexts':v2count,
  'independent_validation':'SEPARATE_GROUP_AUDIT_REQUIRED','Level2_provisional':gate,'scope':'development only; broad statistical/generalization claims prohibited'})
 print(json.dumps(read(run/'offline_gate.json'),ensure_ascii=False,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);evaluate(p.parse_args().run.resolve())
