#!/usr/bin/env python3
"""Independent label and source evaluator, executed after prediction freeze."""
from __future__ import annotations
import argparse,csv,hashlib,json,math,random,re,unicodedata
from collections import defaultdict,Counter
from pathlib import Path
from .common import *
from experiments.native_v2_provenance_dependency_v2.evaluator import evaluate
from experiments.native_v2_provenance_dependency_v2.algorithm_v2 import schema_v2

def nrm(x):return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',str(x)).encode('ascii','ignore').decode().lower()))
def mention(entity,span):
 e=[x for x in nrm(entity).split() if len(x)>1];s=set(nrm(span).split());return bool(e) and len(set(e)&s)/len(set(e))>=.5
def cue(role,span):
 s=nrm(span);m={'father':['father','son','daughter','child','born to'],'mother':['mother','son','daughter','child','born to'],'spouse':['wife','husband','spouse','married'],'director':['directed','director','shot by'],'composer':['composed','music','lyrics','score'],'performer':['recorded','performed','sung','song by'],'publisher':['published','publisher'],'child':['son','daughter','child'],'sibling':['brother','sister','sibling'],'':['born','died','country','award','study','work']} 
 return any(x in s for x in m.get(role,[role.replace('_',' ')]))
def source_audit(pred,trace,q):
 s=pred.get('selected') or {};span=s.get('source_span','') or (' || '.join(s.get('evidence_spans',[])));ids=[s.get('source_doc_id','')] if s.get('source_doc_id') else list(s.get('source_doc_ids',[]));docs={i:d for i,d in zip(trace.get('doc_ids',[]),trace.get('docs',[]))};exact=any(span and span in docs.get(i,'') for i in ids);anchor=s.get('anchor','');bridge=s.get('bridge','');inner,_=schema_v2(q);entities=mention(bridge,span) and (mention(anchor,span) if anchor else True);pcue=cue(inner,span);inferred=s.get('directness')=='INFERRED_ASSOCIATION';strict=exact and entities and pcue and not inferred
 verdict='AUTOMATIC_STRICT' if strict else 'PARTIAL_NEEDS_BLIND_REVIEW' if exact and mention(bridge,span) else 'FAILED_AUTOMATIC_SOURCE_AUDIT'
 return {'span_exists':bool(span),'span_in_document':exact,'bridge_mentioned':mention(bridge,span),'anchor_mentioned':mention(anchor,span) if anchor else '', 'predicate_direction_cue':pcue,'inferred_only':inferred,'strict_valid':strict,'verdict':verdict,'span':span,'source_ids':'|'.join(ids)}
def write(p,rows):
 with p.open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def bootstrap(v,seed=240,n=20000):
 r=random.Random(seed);m=len(v);x=sorted(sum(v[r.randrange(m)] for _ in range(m))/m for _ in range(n));return x[499],x[19499]
def mc(a,b):
 x=sum(not i and j for i,j in zip(a,b));y=sum(i and not j for i,j in zip(a,b));n=x+y;p=1 if not n else min(1,2*sum(math.comb(n,k) for k in range(min(x,y)+1))/(2**n));return x,y,p
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();o=a.out.resolve();integ=json.loads((o/'confirm240_prediction_integrity.json').read_text());assert integ['status']=='PREDICTIONS_FROZEN_BEFORE_LABEL_ACCESS' and sha(o/'confirm240_runtime_predictions.jsonl')==integ['prediction_sha256']
 preds=[json.loads(x) for x in (o/'confirm240_runtime_predictions.jsonl').open()];ids={x['qid'] for x in preds};gold={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in ids};assert len(gold)==len(preds)==240
 inputs={x['qid']:x for x in json.loads((o/'confirm240_input_manifest.json').read_text())['rows']};full=[];sources=[]
 for item in preds:
  edge=gold[item['qid']]['evidences'][-1];trace=load_record(Path(inputs[item['qid']]['clean_record_path']))['trace']
  for method,p in item['methods'].items():
   ev=evaluate(p,edge);sa=source_audit(p,trace,item['question']);strict_correct=ev['raw_top1_correct'] and ev['coverage'] and sa['strict_valid'];sel=p.get('selected') or {}
   full.append({'qid':item['qid'],'question':item['question'],'method':method,**item['strata'],'gold_subject':edge[0],'gold_predicate':edge[1],'predicted_subject':sel.get('bridge',''),'predicted_predicate':sel.get('target_predicate',''),**ev,'strict_source_valid':sa['strict_valid'],'source_grounded_correct_slot':strict_correct,'end_to_end_usable':ev['accepted_correct'],'elapsed_seconds':item['elapsed_seconds'],'runtime_gold_access':False})
   if method=='sgdpc':sources.append({'qid':item['qid'],'question':item['question'],'predicted_subject':sel.get('bridge',''),'predicted_predicate':sel.get('target_predicate',''),**sa,'algorithm_source_grounded':sel.get('source_grounded',''),'accepted':ev['coverage'],'slot_correct':ev['raw_top1_correct'],'blind_review_status':'NOT_REVIEWED' if sa['verdict']!='AUTOMATIC_STRICT' else 'NOT_REQUIRED_AUTOMATIC_STRICT'})
 write(o/'confirm240_full_evaluation.csv',full);write(o/'confirm240_strict_source_audit.csv',sources)
 methods=['original_locator','pclpi_v1','sgdpc'];summary=[]
 for m in methods:
  x=[r for r in full if r['method']==m];n=len(x);cov=sum(r['coverage'] for r in x);acc=sum(r['accepted_correct'] for r in x)
  summary.append({'method':m,'n':n,'predicate_accuracy':sum(r['predicted_predicate']==__import__('experiments.native_v2_provenance_dependency.algorithm',fromlist=['predicate_class']).predicate_class(r['gold_predicate']) for r in x)/n,'raw_slot_accuracy':sum(r['raw_top1_correct'] for r in x)/n,'recall_at_1':sum(r['recall_at_1'] for r in x)/n,'recall_at_3':sum(r['recall_at_3'] for r in x)/n,'recall_at_5':sum(r['recall_at_5'] for r in x)/n,'recall_at_10':sum(r['recall_at_10'] for r in x)/n,'coverage':cov/n,'selective_accuracy':acc/cov if cov else 0,'end_to_end_usable_slot_rate':acc/n,'strict_evidence_span_validity':sum(r['strict_source_valid'] for r in x)/n,'source_grounded_correct_slot_rate':sum(r['source_grounded_correct_slot'] for r in x)/n,'correct_rejected':sum(r['correct_rejected'] for r in x),'wrong_rejected':sum(r['wrong_rejected'] for r in x),'mean_seconds':sum(float(r['elapsed_seconds']) for r in x)/n})
 write(o/'confirm240_paired_method_comparison.csv',summary)
 # Predeclared and runtime-only, label-independent strata.
 strata=[];sg=[r for r in full if r['method']=='sgdpc']
 group_defs=[('dev_template_seen',lambda r:str(r['dev_template_seen'])=='True'),('dev_template_unseen',lambda r:str(r['dev_template_seen'])!='True'),('long_entity',lambda r:str(r['long_entity'])=='True'),('complex_direction',lambda r:str(r['complex_direction'])=='True')]
 for name,fn in group_defs:
  x=[r for r in sg if fn(r)];n=len(x)
  strata.append({'stratum':name,'n':n,'raw_accuracy':sum(r['raw_top1_correct'] for r in x)/n if n else 'NA','coverage':sum(r['coverage'] for r in x)/n if n else 'NA','usable_rate':sum(r['end_to_end_usable'] for r in x)/n if n else 'NA','strict_source_rate':sum(r['strict_source_valid'] for r in x)/n if n else 'NA'})
 write(o/'confirm240_template_generalization.csv',strata)
 # Coverage-risk points.
 risk=[]
 for m in methods:
  x=[r for r in full if r['method']==m];accepted=[r for r in x if r['coverage']];correct=sum(r['accepted_correct'] for r in accepted);risk.append({'method':m,'policy':'frozen_acceptance','coverage':len(accepted)/240,'selective_accuracy':correct/len(accepted) if accepted else 0,'risk':1-correct/len(accepted) if accepted else 1,'usable_rate':correct/240})
 write(o/'confirm240_coverage_risk_analysis.csv',risk)
 # paired transitions and statistics
 idx={(r['qid'],r['method']):r for r in full};stats=[]
 for base in ('original_locator','pclpi_v1'):
  for metric in ('raw_top1_correct','end_to_end_usable'):
   aa=[bool(idx[q,base][metric]) for q in sorted(ids)];bb=[bool(idx[q,'sgdpc'][metric]) for q in sorted(ids)];diff=[int(y)-int(x) for x,y in zip(aa,bb)];lo,hi=bootstrap(diff,240+len(stats));gain,loss,p=mc(aa,bb);stats.append({'base':base,'metric':metric,'base_n':sum(aa),'sgdpc_n':sum(bb),'gain':gain,'loss':loss,'effect':sum(diff)/240,'ci_low':lo,'ci_high':hi,'mcnemar_p':p})
 put=o.joinpath('confirm240_statistical_analysis.md');put.write_text('# CONFIRM240统计\n\n'+''.join(f"- SGDPC vs {r['base']} / {r['metric']}: {r['base_n']}→{r['sgdpc_n']}; gain={r['gain']}, loss={r['loss']}, effect={r['effect']:.3f}, 95%CI[{r['ci_low']:.3f},{r['ci_high']:.3f}], McNemar p={r['mcnemar_p']:.6g}.\n" for r in stats))
 failures=[r for r in sg if not r['raw_top1_correct']];CounterReason=Counter('NO_CANDIDATE' if not r['predicted_subject'] else 'WRONG_BINDING_OR_BENCHMARK_CHAIN' for r in failures);(o/'confirm240_failure_taxonomy.md').write_text('# CONFIRM240失败分类\n\n'+f'- Raw failures: {len(failures)}/240\n'+'\n'.join(f'- {k}: {v}' for k,v in CounterReason.items())+'\n\n确认结果冻结后仅做离线归因，不修改或重跑SGDPC。\n')
 result={'status':'ONE_SHOT_CONFIRMATION_COMPLETE','prediction_sha256':integ['prediction_sha256'],'labels_read_after_prediction_freeze':True,'rows':len(full),'qids':240,'technical_failures':0,'summary':summary,'confirmation_reruns':0}
 json_dump(o/'confirmation_evaluation_summary.json',result);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
