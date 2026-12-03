#!/usr/bin/env python3
from __future__ import annotations
import copy,csv,hashlib,json,os,tempfile
from pathlib import Path
from experiments.dccer_v7_1.audit_quality import edge_matches
from experiments.dccer_v7_1.common import ROOT,V7,read_csv,read_jsonl,sha
from experiments.dccer_v7_1.reference_resolver import ENTITY_PREDICATES
from experiments.dccer_v7_global_dense300.method import improve
from . import VERSION

OUT=ROOT/'runs/20261130_dccer_v71_r3_bottleneck_repair';V71=ROOT/'runs/20261130_dccer_v71_global_dense300';GAP=ROOT/'runs/20261130_dccer_v7_reference_gap_audit_v2';RAW=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'
PRED=OUT/'reference_resolver_r3_predictions_frozen.jsonl';FREEZE=OUT/'reference_resolver_r3_freeze.json'

def jdump(v):return json.dumps(v,ensure_ascii=False,sort_keys=True)
def write_json(path,obj):
 with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2,sort_keys=True);tmp=f.name
 os.replace(tmp,path)
def write_jsonl(path,rows):
 with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8') as f:
  for r in rows:f.write(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n')
  tmp=f.name
 os.replace(tmp,path)
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False,encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
  for r in rows:w.writerow({k:jdump(v) if isinstance(v,(dict,list)) else v for k,v in r.items()})
  tmp=f.name
 os.replace(tmp,path)
def truth(v):return str(v).lower()=='true'

def main():
 freeze=json.loads(FREEZE.read_text())
 if freeze['status']!='FROZEN_BEFORE_GOLD_SUPPORT_POSTHOC_AUDIT' or sha(PRED)!=freeze['prediction_sha256']:raise RuntimeError('PREDICTION_FREEZE_BROKEN')
 rows=read_jsonl(PRED);r3={x['qid']:x for x in rows};oldpred={x['qid']:x for x in read_jsonl(V7/'v7_predictions_frozen.jsonl')};oldq={x['qid']:x for x in read_csv(GAP/'reference_quality_validation.csv')};v71q={x['qid']:x for x in read_csv(V71/'v71_reference_quality_validation.csv')};paired={x['qid']:x for x in read_csv(V7/'v7_vs_v621_paired_results.csv')};obs={x['qid']:x for x in read_jsonl(V71/'fixed300_clean_observable_inputs.jsonl')}
 wanted=set(r3);raw={}
 for x in read_jsonl(RAW):
  if x['id'] in wanted:raw[x['id']]=x
 strict=correct=edges=correct_edges=provfail=0;quality=[]
 for item in rows:
  q=item['qid'];ref=item['reference'];used=set();flags=[];pflags=[];docs={d['index']:d for d in obs[q]['documents']}
  for step in ref.get('evidence',[]):
   match=[(i,t) for i,t in enumerate(raw[q].get('evidences',[])) if i not in used and edge_matches(step,t)];ok=bool(match)
   if match:used.add(match[0][0])
   flags.append(ok);d=docs.get(step.get('source_document_index'));pflags.append(bool(d and hashlib.sha256(d['text'].encode()).hexdigest()==step.get('source_text_sha256') and d['text'][step['span_start']:step['span_end']]==step['evidence_span']))
  isstrict=bool(ref.get('strict_reference_confirmed'));iscorrect=isstrict and bool(flags) and all(flags) and all(pflags)
  if isstrict:strict+=1;correct+=int(iscorrect);edges+=len(flags);correct_edges+=sum(flags);provfail+=sum(not x for x in pflags)
  quality.append({'order':item['order'],'qid':q,'operation':item['operation'],'strict':isstrict,'correct_posthoc':iscorrect,'edge_alignment_posthoc':flags,'provenance_exact':bool(pflags) and all(pflags),'status':ref.get('status'),'audit_gold_usage':'POSTHOC_ONLY_AFTER_R3_FREEZE'})
 oldcorrect={q for q,x in oldq.items() if x['quality_label']=='STRICT_EDGE_ALIGNED'};oldstrict={q for q,x in oldq.items() if truth(x['strict_reference_confirmed'])};r3strict={x['qid'] for x,y in zip(rows,quality) if y['strict']};r3correct={x['qid'] for x,y in zip(rows,quality) if y['correct_posthoc']};known4={q for q,x in v71q.items() if x['quality_class']=='FALSE_POSITIVE_REFERENCE'}
 tests=json.loads((OUT/'reference_independent_semantic_tests.json').read_text());edgep=correct_edges/edges if edges else 0;chainp=correct/strict if strict else 0
 gate=tests['status']=='PASS' and edgep>=.98 and chainp>=.95 and provfail==0 and not {q for q in known4 if q in r3strict and q not in r3correct}
 if not gate:raise RuntimeError('R3_REFERENCE_QUALITY_GATE_FAILED')
 prepared=[];diff=[]
 for base in read_jsonl(V7/'v7_predictions_frozen.jsonl'):
  q=base['qid'];candidate=copy.deepcopy(base);candidate['plan']['observable_reference']=r3[q]['reference'];new,audit=improve(candidate);new['version']=VERSION;new['r3_reference_freeze_sha256']=freeze['prediction_sha256'];new['r3_changed_from_v7']=bool(audit['changed']);prepared.append(new)
  diff.append({'order':base['order'],'qid':q,'operation':base['ir']['operation'],'target':base['plan'].get('target',''),'target_unchanged':base['plan'].get('target','')==new['plan'].get('target',''),'r3_strict_reference':q in r3strict,'r3_reference_correct_posthoc':q in r3correct,'r3_changed_from_v7':bool(audit['changed']),'change_reason':audit['reason'],'old_material_sha256':hashlib.sha256(base['plan'].get('material','').encode()).hexdigest() if base['plan'].get('material') else '','r3_material_sha256':hashlib.sha256(new['plan'].get('material','').encode()).hexdigest() if new['plan'].get('material') else '','v7_valid_distinct_target':paired[q]['valid_distinct_target'],'v7_exposed':paired[q]['v7_exposed'],'v7_strict_success':paired[q]['v7_strict_success'],'opportunity_valid_exposed_failure':paired[q]['valid_distinct_target']=='True' and paired[q]['v7_exposed']=='True' and paired[q]['v7_strict_success']=='False'})
 if any(not x['target_unchanged'] for x in diff):raise RuntimeError('TARGET_CHANGED')
 write_csv(OUT/'reference_resolver_r3_quality_validation.csv',quality);write_csv(OUT/'r3_material_diff.csv',diff);write_jsonl(OUT/'r3_predictions_frozen.jsonl',prepared)
 changed={x['qid'] for x in diff if x['r3_changed_from_v7']};opportunity={x['qid'] for x in diff if x['r3_changed_from_v7'] and x['opportunity_valid_exposed_failure']}
 summary={'status':'PASS_REFERENCE_QUALITY_GATE','strict':strict,'correct':correct,'chain_correctness':chainp,'edges_correct':correct_edges,'edges_total':edges,'edge_precision':edgep,'provenance_failures':provfail,'old_correct_retained':len(oldcorrect&r3correct),'old_correct_rejected':len(oldcorrect-r3strict),'new_strict_vs_v7':len(r3strict-oldstrict),'known_four_incorrect_still_accepted':len({q for q in known4 if q in r3strict and q not in r3correct}),'changed_materials':len(changed),'changed_valid_exposed_failures':len(opportunity),'changed_qids':sorted(changed),'opportunity_qids':sorted(opportunity),'prediction_sha256':freeze['prediction_sha256'],'material_prediction_sha256':sha(OUT/'r3_predictions_frozen.jsonl'),'api_calls':0,'dense_calls':0,'reader_calls':0}
 write_json(OUT/'r3_offline_gate.json',summary);write_json(OUT/'r3_frozen_protocol.json',{'status':'FROZEN_AFTER_REFERENCE_QUALITY_GATE_BEFORE_RETRIEVAL','resolver_version':VERSION,'manifest_sha256':freeze['manifest_sha256'],'global_corpus_sha256':freeze['global_corpus_sha256'],'target_frozen':True,'one_document_per_qid':True,'retriever':'IndependentDense','embedding_model':'nvidia/NV-Embed-v2','top_k':5,'reader_model':'gpt-4o-mini-2024-07-18','temperature':0,**summary})
 print(json.dumps(summary,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
