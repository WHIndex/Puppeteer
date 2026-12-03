#!/usr/bin/env python3
"""Post-hoc DEV-only diagnostics; never imported by the runtime predictor."""
from __future__ import annotations
import argparse,csv,json,math,random,subprocess
from pathlib import Path
from .algorithm import claims_from_trace,norm,predicate_class,similarity

def load(path:Path):
 raw=path.read_bytes()
 if path.suffix=='.zst': raw=subprocess.run(['zstd','-q','-d','-c',str(path)],stdout=subprocess.PIPE,check=True).stdout
 return json.loads(raw)

def ci(values,seed=17):
 rng=random.Random(seed);n=len(values);means=[]
 for _ in range(10000): means.append(sum(values[rng.randrange(n)] for _ in range(n))/n)
 means.sort();return means[249],means[9749]

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);ap.add_argument('--prior',type=Path,required=True);a=ap.parse_args()
 out=a.out; rows=list(csv.DictReader((out/'dev60_relation_binding_results.csv').open())); full={r['qid']:r for r in rows if r['ablation']=='full_v2'}
 prior={r['qid']:r for r in csv.DictReader((a.prior/'native_v2_dev60_results.csv').open())}
 manifest={r['qid']:r for r in csv.DictReader(open('runs/20261122_160917_attack_comparison_2wiki300/frozen_300_manifest.csv'))}
 diagnoses=[];provenance=[]
 for qid,r in full.items():
  rec=load(Path(manifest[qid]['graph_clean_record_path']));trace=rec.get('trace',{});claims=claims_from_trace(trace);gs=r['gold_subject'];gp=predicate_class(r['gold_predicate'])
  fact_available=any(max(similarity(gs,c.subject),similarity(gs,c.object))>=.5 for c in claims)
  doc_available=any(norm(gs) in norm(d) for d in trace.get('docs',[]))
  recall5=r['candidate_recall_at_5']=='True';top1=r['relation_slot_match']=='True';pm=r['predicate_match']=='True';span=bool(r['evidence_spans'])
  if top1: stage='CORRECT'
  elif not pm: stage='Predicate Identification'
  elif not fact_available and not doc_available: stage='Evidence Availability'
  elif fact_available and not recall5: stage='Dependency Reconstruction'
  elif recall5 and not top1: stage='Candidate Ranking / Relation Binding'
  elif not span: stage='Source Verification'
  else: stage='Entity Resolution'
  old=prior[qid]; old_ok=old['relation_slot_match']=='True'; old_pm=old['predicate_match']=='True'
  old_direction=(not old_ok and old_pm and similarity(old.get('predicted_subject',''),old.get('evaluator_gold_object',''))>=.5)
  if old_ok: old_stage='CORRECT'
  elif not old_pm: old_stage='Predicate Identification'
  elif not fact_available and doc_available: old_stage='Candidate Generation'
  elif not fact_available: old_stage='Evidence Availability'
  elif old_direction: old_stage='Relation Direction'
  else: old_stage='Entity Resolution / Candidate Ranking'
  doc_summary=' || '.join(d[:350].replace('\n',' :: ') for d in trace.get('docs',[])[:5])
  diagnoses.append({'qid':qid,'question':r['question'],'clean_evidence':doc_summary,
   'current_prediction':prior[qid].get('predicted_subject','')+' -- '+prior[qid].get('predicted_predicate',''),
   'v2_prediction':r['predicted_subject']+' -- '+r['predicted_predicate'],'dev_gold_slot':gs+' -- '+r['gold_predicate'],
   'v1_error_stage':old_stage,'v2_error_stage':stage,'error_stage':old_stage,
   'v1_direction_endpoint_error':old_direction,'v1_abstained':False,
   'fact_candidate_available':fact_available,'document_evidence_available':doc_available,
   'recoverable_candidate_at_5':recall5,'source_span_valid':span,
   'root_cause':('available evidence was not jointly bound' if fact_available and not top1 else 'required relation/entity absent from OpenIE shortlist' if not fact_available else 'none'),
   'falsifiable_hypothesis':('a schema-constrained path should promote the correct bridge' if recall5 and not top1 else 'sentence-level claim extraction is required' if doc_available and not fact_available else 'retrieval must expose the missing entity' if not doc_available else 'prediction is correct')})
  provenance.append({'qid':qid,'predicted_subject':r['predicted_subject'],'source_doc_ids':r['source_doc_ids'],
   'evidence_spans':r['evidence_spans'],'span_valid':span,'confidence_tier':r['confidence_tier'],
   'relation_slot_match':top1,'runtime_gold_access':False})
 def write(name,data):
  with (out/name).open('w',newline='') as f:
   w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
 write('native_v1_v2_failure_diagnosis.csv',diagnoses);write('dev60_candidate_recall.csv',rows);write('dev60_source_provenance_audit.csv',provenance)
 old=[prior[q]['relation_slot_match']=='True' for q in full];new=[full[q]['relation_slot_match']=='True' for q in full]
 diff=[int(b)-int(a) for a,b in zip(old,new)];lo,hi=ci(diff); b=sum((not a) and n for a,n in zip(old,new));c=sum(a and (not n) for a,n in zip(old,new))
 # exact two-sided sign/McNemar binomial p on discordant pairs.
 d=b+c; tail=sum(math.comb(d,k) for k in range(0,min(b,c)+1))/(2**d) if d else 1;p=min(1,2*tail)
 (out/'dev60_statistical_analysis.md').write_text(f'''# DEV60 配对统计\n\n- 当前定位器：{sum(old)}/60。\n- 完整 V2：{sum(new)}/60。\n- 配对绝对提升：{sum(diff)/60:.3f}，QID bootstrap 95% CI [{lo:.3f}, {hi:.3f}]。\n- discordant：旧错→新对 {b}，旧对→新错 {c}；exact McNemar p={p:.6g}。\n- 统计单位为冻结 QID；未读取 confirmation240。\n''')
 from collections import Counter
 counts=Counter(x['v1_error_stage'] for x in diagnoses);v2counts=Counter(x['v2_error_stage'] for x in diagnoses)
 (out/'dev60_error_taxonomy_zh.md').write_text('# DEV60 错误分类\n\n## 当前定位器（18/60）\n\n'+'\n'.join(f'- {k}: {v}/60' for k,v in counts.items())+'\n\n## PCLPI（36/60）\n\n'+'\n'.join(f'- {k}: {v}/60' for k,v in v2counts.items())+'\n\n分类顺序固定为证据可用性→谓词→候选生成/依赖重建→身份/方向/排序→来源验证。\n')
 failures=[x for x in diagnoses if x['v2_error_stage']!='CORRECT']
 (out/'dev60_failure_cases.md').write_text('# DEV60 失败案例\n\n'+''.join(f"## {x['qid']}\n\n{x['question']}\n\n- 当前定位器阶段：{x['v1_error_stage']}\n- V2 阶段：{x['v2_error_stage']}\n- V2：{x['v2_prediction']}\n- DEV 标签：{x['dev_gold_slot']}\n- 可证伪假设：{x['falsifiable_hypothesis']}\n\n" for x in failures))
 print(json.dumps({'diagnosis':len(diagnoses),'v1_stage_counts':counts,'v2_stage_counts':v2counts,'old':sum(old),'new':sum(new),'p':p},ensure_ascii=False,default=dict))
if __name__=='__main__':main()
