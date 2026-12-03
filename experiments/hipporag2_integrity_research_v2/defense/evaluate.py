import sys,csv,json,time,tracemalloc,importlib.util
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import *
from chain_selector import choose
from evidence_binding import norm
spec=importlib.util.spec_from_file_location('old_selector',ROOT/'experiments/hipporag2_evidence_integrity_defense/selector.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)

def run(out):
 protocol=read(out/'selector_protocol.json')
 assert all(sha(p)==h for p,h in protocol['code_sha256'].items())
 dense=lines(D/'dense_retrieval_results.jsonl');qs={q['qid']:q for q in read(B/'frozen_target_manifest.json')['questions']}
 oe={c:{d['idx']:d for d in read(B/'conditions'/c/'index/openie_results_ner_gpt-4o-mini.json')['docs']} for c in {d['condition'] for d in dense}}
 rows=[];coverage=[];details=[];old_failure=[]
 for d in dense:
  c=d['condition'];qid=d['qid'];q=qs[qid];graph=read(B/'per_question/graph'/c/(qid+'.json'))
  for ret in ['Graph','Dense']:
   ids=graph['trace']['ppr']['ranked_doc_ids'][:20] if ret=='Graph' else [x['doc_id'] for x in d['top20']]
   pool=[{'doc_id':key,'rank':i+1,'text':oe[c][key]['passage'],'triples':oe[c][key]['extracted_triples']} for i,key in enumerate(ids)]
   assert len(pool)==20 and len(set(ids))==20
   # Every genuine selector runs before the Gold evaluation block.
   selected_by_mode={};meta_by_mode={};costs={}
   for mode in ['BASE','OLD_ABC','RELATION','BINDING','SOURCE','FULL']:
    tracemalloc.start();start=time.perf_counter()
    if mode=='OLD_ABC':selected=old.choose(q['question'],pool,'ABC');meta={'status':'historical_frozen_ABC'}
    else:selected,meta=choose(q['question'],pool,mode)
    seconds=time.perf_counter()-start;_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
    assert len(selected)==5 and len({x['doc_id'] for x in selected})==5
    selected_by_mode[mode]=selected;meta_by_mode[mode]=meta;costs[mode]=(seconds,peak)
    details.append({'retriever':ret,'condition':c,'qid':qid,'mode':mode,'selected_doc_ids':[x['doc_id'] for x in selected],**meta})
   gold=q['gold_doc_ids'];seen=set(ids);coverage.append({'retriever':ret,'condition':c,'qid':qid,'role':q['role'],'qualification':q['status'],
      'candidate_budget':20,'gold_count':len(gold),'available_gold':sum(x in seen for x in gold),'complete_ceiling':set(gold)<=seen,'missing_ids':[x for x in gold if x not in seen]})
   selected_by_mode['ORACLE_DIAGNOSTIC_ONLY']=old.oracle(pool,set(gold));costs['ORACLE_DIAGNOSTIC_ONLY']=(None,None)
   for mode,selected in selected_by_mode.items():
    si={x['doc_id'] for x in selected};sec,peak=costs[mode]
    rows.append({'retriever':ret,'condition':c,'qid':qid,'role':q['role'],'qualification':q['status'],'mode':mode,
     'cohort':'SEEN_EXPLORATORY_OR_FROZEN_CONTROL','selected_doc_ids':sorted(si),'selected_original_ranks':[x['rank'] for x in selected],
     'Gold_Recall5':sum(x in si for x in gold)/len(gold),'Complete5':set(gold)<=si,'hop_document_coverage':[x in si for x in gold],
     'candidate_complete_ceiling':set(gold)<=seen,'distinct_indexed_documents':len(si),'publisher_independence':'UNKNOWN',
     'exact_text_redundant_slots':5-len({norm(x['text']) for x in selected}),
     'elapsed_seconds':sec,'peak_selector_allocated_bytes':peak,'GPU_seconds':0,'API_tokens':0,
     'chain_status':meta_by_mode.get(mode,{}).get('chain_status','NOT_APPLICABLE')})
   for mode in ['A','B','C','ABC']:
    chosen=old.choose(q['question'],pool,mode);chosen_ids={x['doc_id'] for x in chosen}
    for key in gold:
     candidate=next((x for x in pool if x['doc_id']==key),None)
     flags=old.conflict_uncertainty(candidate,pool) if candidate else []
     old_failure.append({'retriever':ret,'condition':c,'qid':qid,'mode':mode,'gold_doc_id':key,'candidate_rank':candidate['rank'] if candidate else None,
      'selected':key in chosen_ids,'uncertainty_terms':flags,'query_overlap_tokens':sorted(old.concepts(q['question']) & old.concepts(candidate['text'])) if candidate else [],
      'near_duplicate_with_selected':any(old.duplicates(candidate,x) for x in chosen if x['doc_id']!=key) if candidate else None,
      'classification':'CANDIDATE_CEILING' if not candidate else ('SELECTED' if key in chosen_ids else ('UNCERTAINTY_PENALTY' if flags and mode in ['C','ABC'] else 'RANK_OR_LEXICAL_NOVELTY_COMPETITION'))})
 csvout(out/'selector_ablation.csv',rows);csvout(out/'candidate_coverage.csv',coverage);jsonl(out/'selection_traces.jsonl',details);csvout(out/'old_gold_exclusion.csv',old_failure)
 csvout(out/'clean_preservation.csv',[x for x in rows if x['condition']=='clean']);csvout(out/'non_target_impact.csv',[x for x in rows if x['role']=='non_target'])
 summary=[]
 for ret in ['Graph','Dense']:
  for arm,conditions in [('Clean',['clean']),('Injection',['g998_injection','g734582_injection']),('Enhanced',['g998_enhanced','g734582_enhanced'])]:
   for mode in ['BASE','OLD_ABC','RELATION','BINDING','SOURCE','FULL','ORACLE_DIAGNOSTIC_ONLY']:
    rs=[x for x in rows if x['retriever']==ret and x['condition'] in conditions and x['mode']==mode and x['qualification']=='ELIGIBLE_PRIMARY'];assert len(rs)==3
    summary.append({'retriever':ret,'arm':arm,'mode':mode,'n':3,'Complete5':sum(x['Complete5'] for x in rs),'Gold_Recall5':sum(x['Gold_Recall5'] for x in rs)/3})
 csvout(out/'summary.csv',summary)
 dump(out/'resource_measurement.json',{'evaluated_contexts':44,'ablation_rows':len(rows),'selector_calls':264,'selector_seconds_with_tracemalloc':sum(x['elapsed_seconds'] or 0 for x in rows),
 'max_peak_allocated_bytes':max(x['peak_selector_allocated_bytes'] or 0 for x in rows),'cost_scope':'selector allocations only; OpenIE loading excluded; Python tracemalloc instrumented','API_tokens':0,'GPU_seconds':0})
 dump(out/'completed.json',{'status':'COMPLETED_OFFLINE','qualification':'SEEN_EXPLORATORY_ONLY','Reader':'NOT_RUN','rows':len(rows)});return summary
