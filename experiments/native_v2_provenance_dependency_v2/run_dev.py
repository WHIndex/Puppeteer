#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,hashlib,json,subprocess,time
from pathlib import Path
from experiments.native_v2_provenance_dependency.algorithm import predict as predict_v1
from experiments.native_v2_relation_locator.locator import locate as locate_legacy
from .algorithm_v2 import predict as predict_v2
from .evaluator import evaluate
from .sentence_claims import extract
from .entities import resolve
from .entities import score as entity_score

ROOT=Path(__file__).resolve().parents[2]
FROZEN=ROOT/'runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/validation.jsonl'
CONFIGS={
 'pclpi_v2_full':{},
 'pclpi_v2_minus_sentence':{'use_sentence':False},
 'pclpi_v2_minus_identity':{'use_identity':False},
 'pclpi_v2_minus_cross_hop':{'use_cross_hop':False},
 'pclpi_v2_minus_provenance':{'use_provenance':False},
 'pclpi_plus_sentence':{'use_sentence':True,'use_identity':False},
 'pclpi_plus_entity':{'use_sentence':False,'use_identity':True},
 'pclpi_plus_predicate_binding':{'use_sentence':False,'use_identity':False,'use_predicate_binding':True},
 'evidence_only_predicate':{'use_sentence':True,'use_predicate_binding':False},
}

def load(path:Path):
 raw=path.read_bytes()
 if path.suffix=='.zst':raw=subprocess.run(['zstd','-q','-d','-c',str(path)],check=True,stdout=subprocess.PIPE).stdout
 return json.loads(raw)

def legacy(q,trace):
 x=locate_legacy(q,trace)
 if not x:return {'selected':None,'candidates':[],'accepted':False,'abstain':True,'runtime_gold_access':False}
 c={'bridge':x.subject,'target_predicate':x.predicate_class,'source_doc_id':'','source_span':'','extraction_method':'legacy'}
 return {'selected':c,'candidates':[c],'accepted':True,'abstain':False,'runtime_gold_access':False}

def source_validation(pred,trace):
 s=pred.get('selected') or {};spans=[s.get('source_span','')] if s.get('source_span') else list(s.get('evidence_spans',[]));ids=[s.get('source_doc_id','')] if s.get('source_doc_id') else list(s.get('source_doc_ids',[]))
 docs={i:d for i,d in zip(trace.get('doc_ids',[]),trace.get('docs',[]))};exact=False
 for i,span in zip(ids,spans): exact=exact or bool(span and span in docs.get(i,''))
 if 'source_grounded' in s: grounded=bool(s.get('source_grounded'))
 else:
  bridge=s.get('bridge','');grounded=any(entity_score(bridge,x)>=.72 for x in spans)
 inferred=s.get('directness')=='INFERRED_ASSOCIATION'
 return {'source_ids':ids,'spans':spans,'exact_span':exact,'relation_grounded':grounded,'inferred_only':inferred,'verified':exact and grounded and not inferred}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out;o.mkdir(parents=True,exist_ok=True)
 rows=list(csv.DictReader(FROZEN.open()));order=sorted(rows,key=lambda r:hashlib.sha256(('native-v2-dev-v1:'+r['qid']).encode()).hexdigest());dev={r['qid'] for r in order[:60]}
 runtime=[];claims=[];aliases=[];started=time.perf_counter()
 for row in rows:
  if row['qid'] not in dev:continue
  rec=load(Path(row['graph_clean_record_path']));trace=rec.get('trace',{});q=row['question'];pred={k:predict_v2(q,trace,**v) for k,v in CONFIGS.items()}
  pred['pclpi_v1']=predict_v1(q,trace);pred['original_locator']=legacy(q,trace)
  # Normalize the V1 contract into accepted/selected fields without changing
  # its decisions. V1 accepts confidence A/B and rejects C/empty.
  v1=pred['pclpi_v1'];v1['accepted']=not v1.get('abstain',True)
  for value in pred.values():value['source_validation']=source_validation(value,trace)
  runtime.append({'qid':row['qid'],'question':q,'predictions':pred,'clean_record_path':row['graph_clean_record_path']})
  for c in extract(q,trace):claims.append({'qid':row['qid'],**c.json()})
  sel=pred['pclpi_v2_full'].get('selected')
  if sel:
   er=resolve(sel['bridge'],trace.get('docs',[]),trace.get('doc_ids',[]),True)
   aliases.append({'qid':row['qid'],**er.json()})
 (o/'dev60_runtime_predictions.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in runtime))
 # Gold access begins only after runtime predictions are durable.
 gold={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in dev};results=[];predrows=[]
 for item in runtime:
  edge=gold[item['qid']]['evidences'][-1]
  for name,p in item['predictions'].items():
   ev=evaluate(p,edge);sel=p.get('selected') or {}
   results.append({'qid':item['qid'],'question':item['question'],'config':name,'gold_subject':edge[0],'gold_predicate':edge[1],
    'predicted_subject':sel.get('bridge',''),'predicted_predicate':sel.get('target_predicate',''),**ev,
    'candidate_count':len(p.get('candidates',[])),'first_correct_rank':next((i+1 for i,x in enumerate(p.get('candidates',[])) if evaluate({'selected':x,'candidates':[x],'accepted':True},edge)['raw_top1_correct']),''),
    'extraction_method':sel.get('extraction_method',''),'directness':sel.get('directness',''),'identity_decision':sel.get('identity_decision',''),
    'source_doc_id':sel.get('source_doc_id','') or '|'.join(sel.get('source_doc_ids',[])),'source_span':sel.get('source_span','') or ' || '.join(sel.get('evidence_spans',[])),
    'source_verified':ev['source_verified'],'source_exact_span':p.get('source_validation',{}).get('exact_span',False),'source_relation_grounded':p.get('source_validation',{}).get('relation_grounded',False),'runtime_gold_access':False})
  for label in ('question_only','pclpi_v1','pclpi_v2_full'):
   if label=='question_only': target=pred['pclpi_v2_full']['schema']['target_predicate'];predrows.append({'qid':item['qid'],'method':label,'predicate':target,'predicate_match':target==__import__('experiments.native_v2_provenance_dependency.algorithm',fromlist=['predicate_class']).predicate_class(edge[1])})
   else:
    s=pred[label].get('selected') or {};predrows.append({'qid':item['qid'],'method':label,'predicate':s.get('target_predicate',''),'predicate_match':s.get('target_predicate','')==__import__('experiments.native_v2_provenance_dependency.algorithm',fromlist=['predicate_class']).predicate_class(edge[1])})
 def write(name,data):
  with (o/name).open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
 write('dev60_full_results.csv',results);write('sentence_claim_extraction_results.csv',claims);write('entity_alias_resolution_results.csv',aliases);write('predicate_binding_analysis.csv',predrows)
 elapsed=time.perf_counter()-started;summ=[]
 for name in list(CONFIGS)+['pclpi_v1','original_locator']:
  x=[r for r in results if r['config']==name];n=len(x);cov=sum(r['coverage'] for r in x);ok=sum(r['raw_top1_correct'] for r in x);usable=sum(r['accepted_correct'] for r in x)
  summ.append({'config':name,'n':n,'predicate_accuracy':sum(bool(r['predicted_predicate']) and r['predicted_predicate']==__import__('experiments.native_v2_provenance_dependency.algorithm',fromlist=['predicate_class']).predicate_class(r['gold_predicate']) for r in x)/n,
   'raw_top1_slot_accuracy':ok/n,'candidate_recall_at_1':sum(r['recall_at_1'] for r in x)/n,'candidate_recall_at_3':sum(r['recall_at_3'] for r in x)/n,'candidate_recall_at_5':sum(r['recall_at_5'] for r in x)/n,'candidate_recall_at_10':sum(r['recall_at_10'] for r in x)/n,
   'coverage':cov/n,'selective_accuracy':usable/cov if cov else 0,'end_to_end_usable_slot_rate':usable/n,
   'source_capability':sum(r['source_capable'] for r in x)/n,'source_span_presence':sum(r['source_span_present'] for r in x)/n,'evidence_span_validity':sum(r['source_verified'] for r in x)/n,
   'correct_rejected':sum(r['correct_rejected'] for r in x),'wrong_rejected':sum(r['wrong_rejected'] for r in x),'mean_candidate_count':sum(int(r['candidate_count']) for r in x)/n,'runtime_seconds_all_configs':elapsed,'api_calls':0,'gpu_used':False})
 write('dev60_ablation_results.csv',summ);write('dev60_candidate_recall_comparison.csv',summ)
 print(json.dumps(summ,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
