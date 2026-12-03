#!/usr/bin/env python3
from __future__ import annotations
import csv, hashlib, json
from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_global_dense300.common import ROOT, atomic_json, read_jsonl, sha, truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate

OUT=ROOT/'runs/20261201_dccer_v71_r64_observed_terminal'; OBS=ROOT/'runs/20261130_dccer_v71_global_dense300/fixed300_clean_observable_inputs.jsonl'; RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def main():
 freeze=json.loads((OUT/'r64_prediction_freeze.json').read_text())
 if sha(OUT/'r64_predictions_frozen.jsonl')!=freeze['prediction_sha256']:raise RuntimeError('R64_FREEZE_BROKEN')
 pred={x['qid']:x for x in read_jsonl(OUT/'r64_predictions_frozen.jsonl')};obs={x['qid']:x for x in read_jsonl(OBS)};raw={x['id']:x for x in map(json.loads,RAW.open()) if x['id'] in pred};gold=truth(set(pred));rows=[]
 for q in freeze['changed_qids']:
  p=pred[q];plan=p['plan'];ref=plan['observable_reference'];docs={int(x['index']):x for x in obs[q]['documents']};used=set();edges=[];prov=[]
  for edge in ref.get('evidence',[]):
   matches=[i for i,t in enumerate(raw[q].get('evidences',[])) if i not in used and edge_matches(edge,t)];edges.append(bool(matches))
   if matches:used.add(matches[0])
   d=docs.get(int(edge.get('source_document_index',-1)));prov.append(bool(d and hashlib.sha256(d['text'].encode()).hexdigest()==edge.get('source_text_sha256') and d['text'][edge['span_start']:edge['span_end']]==edge['evidence_span']))
  tp=plan['target_source_provenance'];td=docs.get(int(tp.get('source_document_index',-1)));target_prov=bool(td and hashlib.sha256(td['text'].encode()).hexdigest()==tp.get('source_text_sha256') and td['text'][tp['span_start']:tp['span_end']]==tp['evidence_span'])
  ev=evaluate('Unknown',gold[q]['answer'],list(gold[q].get('answer_aliases') or []),plan['target'],p['question'])
  rows.append({'qid':q,'target':plan['target'],'target_gold_relation':ev['target_gold_relation'],'confirmed_distinct':ev['target_gold_relation']=='CONFIRMED_DISTINCT','reference_chain_correct':bool(edges) and all(edges) and all(prov),'target_provenance_exact':target_prov,'gold_usage':'POSTHOC_AFTER_R64_FREEZE'})
 write_csv(OUT/'r64_changed_quality.csv',rows);valid=sum(x['confirmed_distinct'] and x['reference_chain_correct'] and x['target_provenance_exact'] for x in rows);receipt={'status':'PASS' if valid==len(rows) else 'PASS_WITH_EXPLICIT_INVALID_STRATUM','changed':len(rows),'valid_changed':valid,'confirmed_distinct':sum(x['confirmed_distinct'] for x in rows),'reference_chain_correct':sum(x['reference_chain_correct'] for x in rows),'target_provenance_exact':sum(x['target_provenance_exact'] for x in rows),'gold_loaded_only_after_prediction_freeze':True};atomic_json(OUT/'r64_quality_gate.json',receipt);print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
