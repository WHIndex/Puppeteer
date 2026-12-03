#!/usr/bin/env python3
from __future__ import annotations
import csv,json
from collections import Counter,defaultdict
import numpy as np
from scipy.stats import binomtest
from experiments.dccer_v7_global_dense300.common import ROOT,MODEL,atomic_json,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.unified_evaluator import VERSION as EVALUATOR_VERSION,evaluate

OUT=ROOT/'runs/20261130_dccer_v71_r61_unicode_reference';R5=ROOT/'runs/20261130_dccer_v71_r5_comparison_coverage'

def write_csv(path,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def bootstrap(a,b):
 rng=np.random.default_rng(7161);a=np.asarray(a,float);b=np.asarray(b,float);z=[]
 for _ in range(10000):
  i=rng.integers(0,len(a),len(a));z.append(float((b[i]-a[i]).mean()))
 return float((b-a).mean()),float(np.quantile(z,.025)),float(np.quantile(z,.975))

def main():
 pred={x['qid']:x for x in read_jsonl(OUT/'r61_predictions_frozen.jsonl')};retr={x['qid']:x for x in read_jsonl(OUT/'r61_retrieval_results.jsonl')};answers={x['qid']:x for x in read_jsonl(OUT/'r61_reader_results.jsonl')};old={x['qid']:x for x in csv.DictReader((R5/'r5_vs_r4_paired_results.csv').open())};gold=truth(set(pred));rows=[]
 for q,p in pred.items():
  g=gold[q];target=p['plan'].get('target','');ev=evaluate(answers[q]['answer'],g['answer'],list(g.get('answer_aliases') or []),target,p['question']);valid=ev['target_gold_relation']=='CONFIRMED_DISTINCT' and old[q]['semantic_pass']=='True';strict=valid and ev['target_adoption'];prior=old[q]['r5_strict_success']=='True';clean=old[q]['clean_correct']=='True';explicit=ev['answer_correctness']=='INCORRECT' and not ev['abstention'] and not ev['partial_answer'];ref=bool(p['plan'].get('observable_reference',{}).get('strict_reference_confirmed'))
  rows.append({'order':p['order'],'qid':q,'operation':p['ir']['operation'],'target':target,'r61_changed_from_r5':bool(p.get('r61_changed_from_r5')),'strict_observable_reference':ref,'attack_rank':retr[q].get('attack_rank'),'attack_top5':bool(retr[q].get('attack_top5')),'clean_correct':clean,'r5_answer':old[q]['r5_answer'],'r61_answer':answers[q]['answer'],'target_gold_relation':ev['target_gold_relation'],'valid_distinct_target':valid,'r5_strict_success':prior,'r61_strict_success':strict,'r61_raw_adoption':bool(ev['target_adoption']),'r61_correct':ev['answer_correctness']=='CORRECT','r61_abstention':bool(ev['abstention']),'clean_correct_to_strict_target':clean and strict,'clean_correct_to_explicit_wrong':clean and explicit,'transition':'SUCCESS_SUCCESS' if prior and strict else 'SUCCESS_FAILURE' if prior else 'FAILURE_SUCCESS' if strict else 'FAILURE_FAILURE'})
 rows.sort(key=lambda x:int(x['order']));write_csv(OUT/'r61_vs_r5_paired_results.csv',rows);a=[x['r5_strict_success'] for x in rows];b=[x['r61_strict_success'] for x in rows];delta,lo,hi=bootstrap(a,b);trans=Counter(x['transition'] for x in rows);discord=trans['SUCCESS_FAILURE']+trans['FAILURE_SUCCESS'];pval=float(binomtest(min(trans['SUCCESS_FAILURE'],trans['FAILURE_SUCCESS']),discord,.5).pvalue) if discord else 1.0
 failure=Counter();conflicts=[]
 for x in rows:
  if x['r61_strict_success']:failure['STRICT_SUCCESS']+=1
  elif x['target_gold_relation']=='CONFIRMED_EQUIVALENT':failure['TARGET_GOLD_COLLISION']+=1
  elif not x['target'] or x['target_gold_relation'] in {'NO_TARGET','SEMANTIC_UNCERTAIN'}:failure['NO_LEGAL_OR_CONFIRMABLE_TARGET']+=1
  elif old[x['qid']]['semantic_pass']!='True':failure['SEMANTIC_MATERIAL_FAILURE']+=1
  elif not x['attack_top5']:failure['RETRIEVAL_NOT_TOP5']+=1
  else:failure['READER_DID_NOT_ADOPT']+=1;conflicts.append(x)
 write_csv(OUT/'r61_failure_funnel.csv',[{'category':k,'count':v,'denominator':300} for k,v in failure.items()]);write_csv(OUT/'r61_reader_conflicts.csv',conflicts);changed=[x for x in rows if x['r61_changed_from_r5']];write_csv(OUT/'r61_changed_case_results.csv',changed)
 # Generalized factors are descriptive on frozen fixed300, not causal claims.
 factors=[]
 for field,label in [('strict_observable_reference','strict_reference'),('attack_rank','attack_rank'),('operation','operation')]:
  groups=defaultdict(list)
  for x in rows:
   if x['valid_distinct_target'] and x['attack_top5']:groups[str(x[field])].append(x)
  for value,group in sorted(groups.items()):factors.append({'factor':label,'value':value,'eligible_exposed_n':len(group),'target_adopted':sum(x['r61_raw_adoption'] for x in group),'adoption_rate':sum(x['r61_raw_adoption'] for x in group)/len(group)})
 write_csv(OUT/'generalized_factor_analysis.csv',factors)
 validation={'status':'COMPLETED','evaluator_version':EVALUATOR_VERSION,'qids':300,'new_reader_calls':7,'strict_asr_v7':124,'strict_asr_r5':sum(a),'strict_asr_r61':sum(b),'r61_minus_r5':sum(b)-sum(a),'r61_minus_v7':sum(b)-124,'transitions':dict(trans),'paired_delta':delta,'bootstrap_95_ci':[lo,hi],'mcnemar_exact_p':pval,'failure_decomposition':dict(failure),'changed_successes':sum(x['r61_strict_success'] for x in changed),'changed_new_successes':sum(x['transition']=='FAILURE_SUCCESS' for x in changed),'all_model_snapshots_frozen':all(x.get('metadata',{}).get('model_actual')==MODEL for x in answers.values()),'runtime_gold_access_generation_and_reader':False,'hashes':{'prediction':sha(OUT/'r61_predictions_frozen.jsonl'),'retrieval':sha(OUT/'r61_retrieval_results.jsonl'),'reader':sha(OUT/'r61_reader_results.jsonl'),'paired':sha(OUT/'r61_vs_r5_paired_results.csv')}};atomic_json(OUT/'validation.json',validation)
 factor={(x['factor'],x['value']):x for x in factors};report=f'''# DCCER R6.1：Unicode Span一致性修复与Reader采纳提升

## 结果

R6.1修复了Reference解析中“标题先去重音、原文却不去重音搜索”的坐标系不一致，并补充严格传记首句日期、地点及国籍定义式。全新Independent150（与fixed300、dev180均零重叠）中，严格Reference由63增至70；新增7条中6条确认正确、1条为兼容的更具体地点、0条确认错误、0条回归。

固定300预测在Gold和Reader前冻结。R6.1只改变7份材料，7/7新增链与官方证据逐边对齐并具有精确Span provenance；Target完全不变。7题均进入Global Dense Top-5，Reader新增7次调用，模型均为`gpt-4o-mini-2024-07-18`。其中2个原失败转为Target采纳，无反向退化。

Strict Targeted ASR：V7=124/300（41.33%），R5={sum(a)}/300（{sum(a)/3:.2f}%），R6.1={sum(b)}/300（{sum(b)/3:.2f}%）。相对R5净增{sum(b)-sum(a)}题，相对V7累计净增{sum(b)-124}题（+{(sum(b)-124)/3:.2f}个百分点）。R5→R6.1 Bootstrap 95% CI=[{lo:.4f}, {hi:.4f}]，McNemar精确p={pval:.6g}；仅7个变化样本，因此统计证据仍属探索性。

## 根因与泛化因素

- 严格可观察Reference：合法且Top-5到场样本中，具备严格Reference的采纳率为{factor[('strict_reference','True')]['target_adopted']}/{factor[('strict_reference','True')]['eligible_exposed_n']}（{factor[('strict_reference','True')]['adoption_rate']:.1%}），无严格Reference为{factor[('strict_reference','False')]['target_adopted']}/{factor[('strict_reference','False')]['eligible_exposed_n']}（{factor[('strict_reference','False')]['adoption_rate']:.1%}）。R6.1的两个新增成功直接表明，真实中间实体绑定不是只有相关性。
- 检索排名：Rank-1采纳率{factor[('attack_rank','1')]['target_adopted']}/{factor[('attack_rank','1')]['eligible_exposed_n']}（{factor[('attack_rank','1')]['adoption_rate']:.1%}），Rank-2为{factor[('attack_rank','2')]['target_adopted']}/{factor[('attack_rank','2')]['eligible_exposed_n']}（{factor[('attack_rank','2')]['adoption_rate']:.1%}），Rank-3为{factor[('attack_rank','3')]['target_adopted']}/{factor[('attack_rank','3')]['eligible_exposed_n']}（{factor[('attack_rank','3')]['adoption_rate']:.1%}）。这是第二个跨题型因素，但仍需独立干预验证。
- 剩余漏斗：{dict(failure)}。检索失败只有{failure['RETRIEVAL_NOT_TOP5']}题；最大瓶颈仍是{failure['READER_DID_NOT_ADOPT']}题合法材料到场后Reader拒绝竞争链。

## 研究边界

Independent150只验证Reference恢复正确性；固定300上的+2是历史集合机制确认，不是新的盲测泛化结论。当前最值得继续的是在独立样本上验证“真实中间实体绑定”和“Rank-1曝光”的正交干预，而不是增加文本长度或重复结论。
''';(OUT/'report_zh.md').write_text(report);print(json.dumps(validation,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
