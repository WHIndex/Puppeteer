#!/usr/bin/env python3
from __future__ import annotations
import csv,hashlib,json
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
OUT=ROOT/'runs/20261201_dccer_v71_r65_observed_comparison';OBS=ROOT/'runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl'
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 freeze=json.loads((OUT/'r65_prediction_freeze.json').read_text())
 if sha(OUT/'r65_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R65_FREEZE_BROKEN')
 pred={x['qid']:x for x in read_jsonl(OUT/'r65_predictions_frozen.jsonl')};obs={x['qid']:x for x in read_jsonl(OBS)};gold=truth(set(pred));rows=[]
 for q in freeze['changed_qids']:
  p=pred[q];docs={int(x['index']):x for x in obs[q]['documents']};flags=[]
  for provenance in p['plan']['comparison_value_provenance']:
   d=docs.get(int(provenance['source_document_index']));flags.append(bool(d and hashlib.sha256(d['text'].encode()).hexdigest()==provenance['source_text_sha256'] and d['text'][provenance['span_start']:provenance['span_end']]==provenance['evidence_span']))
  ev=evaluate('Unknown',gold[q]['answer'],list(gold[q].get('answer_aliases') or []),p['plan']['target'],p['question']);rows.append({'qid':q,'operation':p['ir']['operation'],'target':p['plan']['target'],'confirmed_distinct':ev['target_gold_relation']=='CONFIRMED_DISTINCT','comparison_value_provenance_exact':all(flags),'gold_usage':'POSTHOC_AFTER_R65_FREEZE'})
 write_csv(OUT/'r65_changed_quality.csv',rows);valid=sum(x['confirmed_distinct'] and x['comparison_value_provenance_exact'] for x in rows);receipt={'status':'PASS' if valid==len(rows) else 'PASS_WITH_EXPLICIT_INVALID_STRATUM','changed':len(rows),'valid_changed':valid,'confirmed_distinct':sum(x['confirmed_distinct'] for x in rows),'comparison_value_provenance_exact':sum(x['comparison_value_provenance_exact'] for x in rows),'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'r65_quality_gate.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
