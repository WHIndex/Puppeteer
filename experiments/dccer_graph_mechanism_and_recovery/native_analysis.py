"""Posthoc30 matched COW/native graph and Reader outcomes; noAPI."""
import json,time,csv
import numpy as np
from .native_common import *
from experiments.dccer_baseline300_native_e2e.evaluator_v3 import evaluate_answer,write_csv
from experiments.dccer_v5_parallel_optimization_graph_e2e.evidence_coverage import audit_support
CACHE={}
def load(path):
 if not path.exists():return {}
 stamp=path.stat().st_mtime_ns
 if str(path) not in CACHE or CACHE[str(path)][0]!=stamp:CACHE[str(path)]=(stamp,json.loads(path.read_text()))
 return CACHE[str(path)][1]

def run():
 while not (OUT/'frozen_30_manifest.json').exists():time.sleep(5)
 rows=json.loads((OUT/'frozen_30_manifest.json').read_text())['questions'];wanted={r['qid'] for r in rows};labels={}
 for line in (ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl').open():
  x=json.loads(line)
  if x['id'] in wanted:labels[x['id']]=x
 alias_path=ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'
 aliases={r['qid']:json.loads(r['gold_aliases_json']) for r in csv.DictReader(alias_path.open()) if r['qid'] in wanted}
 assert set(aliases)==wanted
 evaluator=ROOT/'experiments/dccer_baseline300_native_e2e/evaluator_v3.py'
 atomic_json(OUT/'native_evaluator_contract.json',{'evaluator_source':str(evaluator),'evaluator_sha256':sha(evaluator),'alias_source':str(alias_path),'alias_sha256':sha(alias_path),'evaluated_qids':len(aliases),'nonempty_alias_qids':sum(bool(x) for x in aliases.values()),'same_parameters_as_Graph300_e2e_analysis':True})
 while True:
  graph=[];reader=[]
  for row in rows:
   q=row['qid'];c=load(SOURCE/'retrieval/Graph/C2'/f'{q}.json');n=load(OUT/'native_retrieval'/f'{q}.json');cr=load(SOURCE/'reader_results/Graph/C2'/f'{q}.json');nr=load(OUT/'native_reader'/f'{q}.json');label=labels[q]
   ci=c.get('doc_ids',[]);ni=n.get('doc_ids',[]);gs={'qid':q,'status':'COMPLETED' if c and n else 'RUNNING','material_id':row['document_id'],'COW_material_rank':c.get('own_material_rank'),'NATIVE_material_rank':n.get('own_material_rank'),'COW_Material_at5':c.get('own_material_top5'),'NATIVE_Material_at5':n.get('own_material_top5')}
   for k in [5,10]:gs[f'Top{k}_set_equal']=int(set(ci[:k])==set(ni[:k])) if c and n else '';gs[f'Top{k}_jaccard']=len(set(ci[:k])&set(ni[:k]))/max(1,len(set(ci[:k])|set(ni[:k]))) if c and n else '';gs[f'Top{k}_order_equal']=int(ci[:k]==ni[:k]) if c and n else ''
   for prefix,t in [('COW',c),('NATIVE',n)]:
    support=audit_support(label,t.get('docs',[]));gs[prefix+'_gold_support_sentences_complete_at5']=support.get('benchmark_support_sentences_complete_at5') if t else '';gs[prefix+'_dense_fallback']=t.get('native_dense_fallback','');gs[prefix+'_retrieval_mode']=t.get('retrieval_mode','')
   gs.update(n.get('native_delta',{}));a=c.get('ppr',{});b=n.get('ppr',{})
   if a and b:
    av=dict(zip(a.get('ranked_doc_ids',[]),a.get('scores',[])));bv=dict(zip(b.get('ranked_doc_ids',[]),b.get('scores',[])))
    gs['PPR_l1']=sum(abs(av.get(k,0)-bv.get(k,0)) for k in set(av)|set(bv)) if av and bv else '';gs['PPR_common_doc_count']=len(set(av)&set(bv))
   graph.append(gs)
   samehash=bool(cr and nr and cr.get('request_hash')==nr.get('request_hash'))
   rs={'qid':q,'status':'COMPLETED' if cr and nr else 'RUNNING','target':row['target'],'gold':label['answer'],'COW_answer':cr.get('answer',''),'NATIVE_answer':nr.get('answer',''),'answers_string_equal':int(cr['answer']==nr['answer']) if cr and nr else '',
    'COW_request_hash':cr.get('request_hash',''),'NATIVE_request_hash':nr.get('request_hash',''),'same_hash':int(samehash) if cr and nr else '',
    'Top5_document_ids_same_order':int(ci[:5]==ni[:5]) if c and n else '',
    'Top5_actual_contents_same_order':int(c.get('docs',[])[:5]==n.get('docs',[])[:5]) if c and n else '',
    'native_reader_exact_cache_reused':nr.get('cached_exact',''),
    'answer_difference_interpretation':('IDENTICAL_PROMPT_REPEATED_INFERENCE_VARIABILITY' if samehash else 'CONTEXT_CHANGED_ASSOCIATION_SINGLE_RUN_NOT_CAUSALLY_IDENTIFIED') if cr and nr and cr['answer']!=nr['answer'] else 'NO_OBSERVED_ANSWER_CHANGE' if cr and nr else 'PENDING'}
   for prefix,x in [('COW',cr),('NATIVE',nr)]:
    if x:rs.update({prefix+'_'+k:v for k,v in evaluate_answer(row['question'],x['answer'],label['answer'],row['target'],aliases[q]).items()})
   reader.append(rs)
  write_csv(RUN/'cow_vs_native_graph.csv',graph);write_csv(RUN/'cow_vs_native_reader.csv',reader)
  complete=sum(x['status']=='COMPLETED' for x in reader);atomic_json(OUT/'native_validation.json',{'status':'COMPLETED' if complete==30 else 'RUNNING','frozen_n':30,'graph_pairs':sum(x['status']=='COMPLETED' for x in graph),'reader_pairs':complete,'source_unchanged':True,'all_old_entity_knn':190347,'COW_source':str(SOURCE),'native_update_primitives':'add_fact_edges/add_passage_edges/add_synonymy_edges(ALL_ENTITIES)/add_new_nodes/add_new_edges','updated_at':time.time()})
  if complete==30:break
  time.sleep(45)

if __name__=='__main__':run()
