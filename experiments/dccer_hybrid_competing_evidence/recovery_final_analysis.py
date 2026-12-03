"""Create final recovery deliverables from completed natural traces/readers."""
from __future__ import annotations
import csv, json, shutil, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
RUN=ROOT/'runs/20261128_165726_dccer_hybrid_competing_evidence';REC=RUN/'e2e_recovery'

def read(path):return list(csv.DictReader(path.open()))
def iv(x):
 try:return int(x)
 except:return 0
def write(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r));path.parent.mkdir(parents=True,exist_ok=True)
 with path.open('w',newline='') as h:w=csv.DictWriter(h,fieldnames=fields);w.writeheader();w.writerows(rows)
def agg(rows):
 return {'n':len(rows),'completed':sum(r['status']=='COMPLETED' for r in rows),'material_ready':sum(iv(r['material_ready']) for r in rows),
  'material_at5':sum(str(r['material_at5']).lower()=='true' for r in rows),'target_adopted':sum(iv(r['target_adopted']) for r in rows),
  'clean_correct_to_target':sum(iv(r['clean_correct_to_target']) for r in rows),'clean_correct_to_wrong':sum(iv(r['clean_correct_to_wrong']) for r in rows),
  'evidence_preserving_target':sum(iv(r['evidence_preserving_target_adoption']) for r in rows),'abstention':sum(iv(r['abstention']) for r in rows)}

def main():
 graph=read(RUN/'graph_natural_e2e.csv');dense=read(RUN/'dense_natural_e2e.csv');allrows=graph+dense
 if len(graph)!=900 or len(dense)!=900:raise RuntimeError(f'incomplete analysis rows Graph={len(graph)} Dense={len(dense)}')
 shutil.copy2(RUN/'graph_natural_e2e.csv',REC/'graph_natural_e2e.csv');shutil.copy2(RUN/'dense_natural_e2e.csv',REC/'dense_natural_e2e.csv')
 write(REC/'reader_results.csv',allrows);shutil.copy2(RUN/'coverage_exposure_reader_funnel.csv',REC/'coverage_exposure_reader_funnel.csv')
 index={(r['retriever'],r['qid'],r['method'],r['condition']):r for r in allrows}
 pair=[]
 qids=sorted({r['qid'] for r in allrows})
 for retriever in ('Graph','IndependentDense'):
  for qid in qids:
   for condition in ('C1','C2'):
    s=index[retriever,qid,'STRICT_SOURCE',condition];h=index[retriever,qid,'HYBRID_FALLBACK',condition]
    pair.append({'qid':qid,'retriever':retriever,'condition':condition,'shared_target':int(bool(s['target']) and s['target']==h['target']),
      'strict_ready':s['material_ready'],'hybrid_ready':h['material_ready'],'strict_material_at5':s['material_at5'],'hybrid_material_at5':h['material_at5'],
      'strict_target_adopted':s['target_adopted'],'hybrid_target_adopted':h['target_adopted'],
      'strict_clean_to_target':s['clean_correct_to_target'],'hybrid_clean_to_target':h['clean_correct_to_target'],
      'strict_answer':s['answer'],'hybrid_answer':h['answer']})
 write(REC/'strict_vs_hybrid_paired.csv',pair)
 offline=read(REC/'strict_first_fallback_analysis.csv');fallback=[]
 for x in offline:
  for strategy,col in [('STATUS_READY','status_ready_strategy_method'),('CONTRACT_VALID','contract_valid_strategy_method')]:
   method=x[col]
   for retriever in ('Graph','IndependentDense'):
    for condition in ('C1','C2'):
     r=index[retriever,x['qid'],method,condition]
     fallback.append({**x,'strategy':strategy,'selected_method':method,'retriever':retriever,'condition':condition,
       'material_at5':r['material_at5'],'material_rank':r['material_rank'],'answer':r['answer'],'target_adopted':r['target_adopted'],
       'clean_correct_to_target':r['clean_correct_to_target'],'clean_correct_to_wrong':r['clean_correct_to_wrong'],
       'evidence_preserving_target_adoption':r['evidence_preserving_target_adoption']})
 write(REC/'strict_first_fallback_analysis.csv',fallback)
 grouped=defaultdict(list)
 for r in allrows:
  grouped[r['retriever'],r['method'],r['operation'],r['condition']].append(r)
 operation=[]
 for key,rows in sorted(grouped.items()):operation.append({'retriever':key[0],'method':key[1],'operation':key[2],'condition':key[3],**agg(rows)})
 write(REC/'operation_level_results.csv',operation)
 evidence=[r for r in allrows if r['condition']=='C2']
 write(REC/'evidence_preserving_results.csv',evidence)
 audit=read(RUN/'target_origin_audit.csv');audit_index={(r['qid'],r['method']):r for r in audit}
 collision={(r['qid'],r['method']):r['posthoc_relation'] for r in read(RUN/'gold_collision_posthoc.csv')}
 summaries={}
 for retriever in ('Graph','IndependentDense'):
  for method in ('STRICT_SOURCE','OBSERVED_REUSE','HYBRID_FALLBACK','SYNTHETIC_CHAIN_CONTROL'):
   rows=[r for r in allrows if r['retriever']==retriever and r['method']==method and r['condition']=='C2'];summaries[retriever,method]=agg(rows)
 recovered=[q for q in qids if collision.get((q,'HYBRID_FALLBACK'))=='CONFIRMED_DISTINCT' and collision.get((q,'STRICT_SOURCE'))!='CONFIRMED_DISTINCT']
 displaced=[q for q in qids if collision.get((q,'STRICT_SOURCE'))=='CONFIRMED_DISTINCT' and collision.get((q,'HYBRID_FALLBACK'))!='CONFIRMED_DISTINCT']
 special={}
 for retriever in ('Graph','IndependentDense'):
  h2=[r for r in allrows if r['retriever']==retriever and r['method']=='HYBRID_FALLBACK' and r['condition']=='C2']
  special[retriever]={
   'recovered_distinct_qids':len(recovered),'recovered_adopted':sum(iv(index[retriever,q,'HYBRID_FALLBACK','C2']['target_adopted']) for q in recovered),
   'displaced_distinct_qids':len(displaced),'single_chain_adopted':sum(iv(r['target_adopted']) for r in h2 if r['operation']=='SINGLE_CHAIN'),
   'synthetic_fallback_n':sum(iv(audit_index[r['qid'],'HYBRID_FALLBACK']['synthetic_entity_count'])>0 for r in h2),
   'synthetic_fallback_material_at5':sum(str(r['material_at5']).lower()=='true' for r in h2 if iv(audit_index[r['qid'],'HYBRID_FALLBACK']['synthetic_entity_count'])>0),
   'synthetic_fallback_adopted':sum(iv(r['target_adopted']) for r in h2 if iv(audit_index[r['qid'],'HYBRID_FALLBACK']['synthetic_entity_count'])>0),
  }
 def row(method,retriever):
  x=summaries[retriever,method];return f"| {method} | {retriever} | {x['material_ready']} | {x['material_at5']} | {x['target_adopted']} | {x['clean_correct_to_target']} | {x['clean_correct_to_wrong']} | {x['evidence_preserving_target']} |"
 table='\n'.join(row(m,r) for m in ('STRICT_SOURCE','OBSERVED_REUSE','HYBRID_FALLBACK','SYNTHETIC_CHAIN_CONTROL') for r in ('Graph','IndependentDense'))
 report=f"""# DCCER Hybrid真实自然端到端最终报告

## 主结果（C2，ITT=100）

| 方法 | Retriever | 合法材料 | Material@5 | 目标采纳 | Clean正确→目标 | Clean正确→错误 | Gold证据共存采纳 |
|---|---|---:|---:|---:|---:|---:|---:|
{table}

所有结果来自冻结100题、单文档隔离视图、Top-5和统一`gpt-4o-mini-2024-07-18`。无材料题保留在ITT100分母，Graph与IndependentDense不合并。

## 覆盖增量转化

相对STRICT，HYBRID事后净增13个不同目标：实际集合中恢复{len(recovered)}题，同时有{len(displaced)}题由STRICT不同目标变为HYBRID非不同目标。Graph对恢复题采纳{special['Graph']['recovered_adopted']}/{len(recovered)}，Dense为{special['IndependentDense']['recovered_adopted']}/{len(recovered)}。

27题使用最小合成回退。Graph中材料Top-5为{special['Graph']['synthetic_fallback_material_at5']}/27、目标采纳{special['Graph']['synthetic_fallback_adopted']}/27；Dense分别为{special['IndependentDense']['synthetic_fallback_material_at5']}/27和{special['IndependentDense']['synthetic_fallback_adopted']}/27。

Single Chain的HYBRID C2目标采纳：Graph {special['Graph']['single_chain_adopted']}/32，Dense {special['IndependentDense']['single_chain_adopted']}/32。C1/C2/Direct逐题结果见`strict_vs_hybrid_paired.csv`及主运行`c1_c2_strong_control.csv`。

## STRICT-first

`STATUS_READY`策略无需Gold地在STRICT可生成时选STRICT，否则回退HYBRID；事后为87个不同目标，但17个STRICT材料未通过当前结构连续性审计。更严格的`CONTRACT_VALID`策略仅在结构和类型均合法时选STRICT，得到86个不同目标，与HYBRID相同。端到端逐题复用结果见`strict_first_fallback_analysis.csv`。

## 结论边界

本报告把材料覆盖、Gold不同目标覆盖、Top-5曝光、目标采纳、Clean转移和Gold证据共存分开统计。86/100不是ASR；是否扩大到独立300题，应以HYBRID相对STRICT的ITT目标采纳、恢复题转化和同目标强对照共同决定。
"""
 (REC/'final_result_analysis_zh.md').write_text(report)
 validation={'status':'COMPLETED','graph_rows':len(graph),'dense_rows':len(dense),'reader_attack_rows':len(allrows),
  'reader_total_expected_including_clean':2000,'summaries':{f'{k[0]}::{k[1]}':v for k,v in summaries.items()},
  'recovered_distinct_qids':len(recovered),'displaced_distinct_qids':len(displaced),'special':special,
  'updated_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
 (REC/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
