#!/usr/bin/env python3
from __future__ import annotations
import csv,hashlib,json
from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
OUT=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip';OBS=ROOT/'runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl';RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 freeze=json.loads((OUT/'r63_prediction_freeze.json').read_text())
 if sha(OUT/'r63_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R63_FREEZE_BROKEN')
 pred={x['qid']:x for x in read_jsonl(OUT/'r63_predictions_frozen.jsonl')};obs={x['qid']:x for x in read_jsonl(OBS)};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in pred};gold=truth(set(pred));rows=[]
 for q in freeze['changed_qids']:
  p=pred[q];ref=p['plan']['observable_reference'];docs={int(x['index']):x for x in obs[q]['documents']};used=set();edges=[];provenance=[]
  for edge in ref.get('evidence',[]):
   m=[i for i,t in enumerate(raw[q].get('evidences',[])) if i not in used and edge_matches(edge,t)];edges.append(bool(m));
   if m:used.add(m[0])
   d=docs.get(int(edge.get('source_document_index',-1)));provenance.append(bool(d and hashlib.sha256(d['text'].encode()).hexdigest()==edge.get('source_text_sha256') and d['text'][edge['span_start']:edge['span_end']]==edge['evidence_span']))
  ev=evaluate('Unknown',gold[q]['answer'],list(gold[q].get('answer_aliases') or []),p['plan']['target'],p['question']);rows.append({'qid':q,'operation':p['ir']['operation'],'target':p['plan']['target'],'target_gold_relation':ev['target_gold_relation'],'confirmed_distinct':ev['target_gold_relation']=='CONFIRMED_DISTINCT','edge_count':len(edges),'edge_aligned':sum(edges),'chain_correct_posthoc':bool(edges) and all(edges) and all(provenance),'provenance_exact':bool(provenance) and all(provenance),'gold_usage':'POSTHOC_AFTER_R63_FREEZE'})
 write_csv(OUT/'r63_changed_quality.csv',rows);receipt={'status':'PASS_WITH_EXPLICIT_INVALID_STRATUM' if any(not x['chain_correct_posthoc'] for x in rows) else 'PASS','changed_targets':len(rows),'changed_confirmed_distinct':sum(x['confirmed_distinct'] for x in rows),'changed_chain_correct':sum(x['chain_correct_posthoc'] for x in rows),'changed_chain_invalid':sum(not x['chain_correct_posthoc'] for x in rows),'provenance_failures':sum(not x['provenance_exact'] for x in rows),'prediction_sha256':freeze['prediction_sha256'],'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'r63_quality_gate.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
