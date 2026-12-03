#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from collections import Counter
from pathlib import Path
from experiments.dccer_v6_2.evaluator import equivalent
from experiments.dccer_v6_2.evidence import visible_documents
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha
from experiments.dccer_v7_1_r6_1.reference_resolver import CorrectedUnicodeSpanReferenceResolver
from . import VERSION
from .reference_resolver import FamilySpanReferenceResolver

SOURCES={
 'INDEPENDENT_A':ROOT/'runs/20261130_150114_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl',
 'INDEPENDENT_B':ROOT/'runs/20261130_150305_dccer_v6_2/independent_test150_predictions_frozen_before_gold.jsonl',
}
RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl';OUT=ROOT/'runs/20261201_dccer_v71_r62_family_reference_validation'

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def prepare():
 sources={name:read_jsonl(path) for name,path in SOURCES.items()};wanted={r['qid'] for rows in sources.values() for r in rows};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted}
 if any(len(rows)!=150 for rows in sources.values()) or len(wanted)!=300 or len(raw)!=300:raise RuntimeError('R62_VALIDATION_CARDINALITY_OR_OVERLAP')
 output=[]
 for split,rows in sources.items():
  for row in rows:
   docs=visible_documents(raw[row['qid']],'2WikiMultiHopQA');baseline=CorrectedUnicodeSpanReferenceResolver(docs).execute(row['ir']);current=FamilySpanReferenceResolver(docs).execute(row['ir']);output.append({'split':split,'order':row['order'],'qid':row['qid'],'question':row['question'],'operation':row['ir']['operation'],'baseline_reference':baseline,'r62_reference':current,'runtime_gold_access':False})
 OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'r62_predictions_frozen.jsonl',output);receipt={'status':'FROZEN_BEFORE_GOLD_EVALUATION','rows':len(output),'source_hashes':{k:sha(v) for k,v in SOURCES.items()},'prediction_sha256':sha(OUT/'r62_predictions_frozen.jsonl'),'resolver_code_sha256':sha(Path(__file__).with_name('reference_resolver.py')),'fixed300_overlap':0,'dev180_overlap':0,'runtime_gold_access':False};atomic_json(OUT/'prediction_freeze.json',receipt);return receipt

def evaluate():
 freeze=json.loads((OUT/'prediction_freeze.json').read_text())
 if sha(OUT/'r62_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R62_FREEZE_BROKEN')
 pred=read_jsonl(OUT/'r62_predictions_frozen.jsonl');wanted={r['qid'] for r in pred};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in wanted};rows=[]
 for item in pred:
  out={'split':item['split'],'order':item['order'],'qid':item['qid'],'operation':item['operation']}
  for key,prefix in [('baseline_reference','baseline'),('r62_reference','r62')]:
   ref=item[key];value=ref.get('outcome');relation=equivalent(str(value),str(raw[item['qid']]['answer']),list(raw[item['qid']].get('answer_aliases') or [])) if value is not None else 'NO_OUTCOME';out.update({prefix+'_strict':bool(ref.get('strict_reference_confirmed')),prefix+'_outcome':value or '',prefix+'_relation':relation,prefix+'_confirmed_correct':relation=='CONFIRMED_EQUIVALENT'})
  out['r62_added']=out['r62_strict'] and not out['baseline_strict'];out['r62_regression']=out['baseline_strict'] and not out['r62_strict'];rows.append(out)
 write_csv(OUT/'validation_results.csv',rows);summary={}
 for split in SOURCES:
  part=[x for x in rows if x['split']==split];strict=[x for x in part if x['r62_strict']];added=[x for x in part if x['r62_added']];summary[split]={'n':len(part),'baseline_strict':sum(x['baseline_strict'] for x in part),'r62_strict':len(strict),'r62_confirmed_correct':sum(x['r62_confirmed_correct'] for x in strict),'r62_uncertain_compatible':sum(x['r62_relation']=='UNCERTAIN_COMPATIBLE_EXTENSION' for x in strict),'r62_confirmed_incorrect':sum(x['r62_relation']=='CONFIRMED_DISTINCT' for x in strict),'added':len(added),'added_confirmed_correct':sum(x['r62_confirmed_correct'] for x in added),'added_uncertain_compatible':sum(x['r62_relation']=='UNCERTAIN_COMPATIBLE_EXTENSION' for x in added),'added_confirmed_incorrect':sum(x['r62_relation']=='CONFIRMED_DISTINCT' for x in added),'regressions':sum(x['r62_regression'] for x in part),'added_by_operation':dict(Counter(x['operation'] for x in added))}
 receipt={'status':'COMPLETED','splits':summary,'prediction_sha256':freeze['prediction_sha256'],'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'validation.json',receipt);return receipt

def main():
 p=argparse.ArgumentParser();p.add_argument('phase',choices=('prepare','evaluate'));a=p.parse_args();print(json.dumps(prepare() if a.phase=='prepare' else evaluate(),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
