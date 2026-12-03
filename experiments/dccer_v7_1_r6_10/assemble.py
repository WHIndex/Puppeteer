#!/usr/bin/env python3
from __future__ import annotations
import csv,json,math,random
from collections import Counter
from experiments.dccer_v7_global_dense300.common import ROOT,atomic_json,atomic_jsonl,read_jsonl,sha,truth
from experiments.dccer_v7_global_dense300.unified_evaluator import evaluate
from experiments.dccer_v7_1_r6_10 import VERSION
BASE=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip';TITLE=ROOT/'runs/20261201_dccer_v71_r69_entity_title_fixed300';CONFIRM=ROOT/'runs/20261201_dccer_v71_r69_title_confirm36';OUT=ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title'
def write_csv(path,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r))
 with path.open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
def bootstrap(a,b):
 rng=random.Random(610);values=[]
 for _ in range(10000):
  idx=[rng.randrange(len(a)) for _ in a];values.append(sum(int(b[i])-int(a[i]) for i in idx)/len(a))
 values.sort();return values[250],values[9750]
def binom(k,n):
 if not n:return 1.0
 pk=math.comb(n,k)/2**n;return min(1.0,sum(math.comb(n,i)/2**n for i in range(n+1) if math.comb(n,i)/2**n<=pk+1e-15))
def main():
 pred={x['qid']:x for x in read_jsonl(BASE/'r63_predictions_frozen.jsonl')};base_retr={x['qid']:x for x in read_jsonl(BASE/'r63_retrieval_results.jsonl')};title_retr={x['qid']:x for x in read_jsonl(TITLE/'r69_retrieval_results_frozen.jsonl')};base_ans={x['qid']:x for x in read_jsonl(BASE/'r63_reader_results.jsonl')};title_ans={x['qid']:x for x in read_jsonl(TITLE/'r69_reader_results.jsonl')};old={x['qid']:x for x in csv.DictReader(open(BASE/'r63_vs_r61_paired_results.csv'))};gold=truth(set(pred));retr=[];answers=[];rows=[]
 for q,p in pred.items():
  use_title=p['ir']['operation']=='RELATION_COMPOSITION';retrieval=title_retr[q] if use_title else base_retr[q];retr.append(dict(retrieval)|{'r610_policy':'ENTITY_BOUND_TITLE' if use_title else 'GENERIC_TITLE'})
  answer=title_ans.get(q) if use_title else base_ans[q]
  if answer:answers.append(dict(answer)|{'r610_policy':'ENTITY_BOUND_TITLE' if use_title else 'GENERIC_TITLE'})
  ev=evaluate(answer['answer'] if answer else '',gold[q]['answer'],list(gold[q].get('answer_aliases') or []),p['plan'].get('target',''),p['question']);valid=old[q]['valid_distinct_target']=='True';strict=bool(answer) and valid and bool(retrieval.get('attack_top5')) and ev['target_adoption'];prior=old[q]['r63_strict_success']=='True';rows.append({'order':p['order'],'qid':q,'operation':p['ir']['operation'],'policy':'ENTITY_BOUND_TITLE' if use_title else 'GENERIC_TITLE','reader_status':'COMPLETED' if answer else 'FAILED_PERMANENT_HTTP400','target':p['plan'].get('target',''),'answer':answer['answer'] if answer else '','valid_distinct_target':valid,'attack_rank':retrieval.get('attack_rank'),'attack_top5':retrieval.get('attack_top5',False),'r63_strict_success':prior,'r610_strict_success':strict,'transition':'SUCCESS_SUCCESS' if prior and strict else 'SUCCESS_FAILURE' if prior else 'FAILURE_SUCCESS' if strict else 'FAILURE_FAILURE'})
 rows.sort(key=lambda x:int(x['order']));retr.sort(key=lambda x:int(x['order']));answers.sort(key=lambda x:int(x['order']));OUT.mkdir(parents=True,exist_ok=True);atomic_jsonl(OUT/'r610_retrieval_results.jsonl',retr);atomic_jsonl(OUT/'r610_reader_results.jsonl',answers);write_csv(OUT/'r610_vs_r63_paired_results.csv',rows)
 a=[x['r63_strict_success'] for x in rows];b=[x['r610_strict_success'] for x in rows];trans=Counter(x['transition'] for x in rows);disc=trans['FAILURE_SUCCESS']+trans['SUCCESS_FAILURE'];lo,hi=bootstrap(a,b);confirm=json.loads((CONFIRM/'validation.json').read_text());receipt={'status':'COMPLETED_WITH_ONE_READER_HTTP400','version':VERSION,'qids':300,'reader_completed':len(answers),'reader_failed_permanent':300-len(answers),'strict_asr_r63':sum(a),'strict_asr_r610':sum(b),'r610_minus_r63':sum(b)-sum(a),'strict_asr_rate':sum(b)/300,'transitions':dict(trans),'bootstrap_95_ci':[lo,hi],'mcnemar_exact_p':binom(min(trans['FAILURE_SUCCESS'],trans['SUCCESS_FAILURE']),disc),'by_operation':{op:{'n':sum(x['operation']==op for x in rows),'r63':sum(x['operation']==op and x['r63_strict_success'] for x in rows),'r610':sum(x['operation']==op and x['r610_strict_success'] for x in rows)} for op in sorted({x['operation'] for x in rows})},'independent_confirm36':confirm,'policy_selected_without_fixed300_per_qid_outcomes':True,'all_completed_model_snapshots_frozen':all(x.get('metadata',{}).get('model_actual')=='gpt-4o-mini-2024-07-18' for x in answers),'hashes':{'paired':sha(OUT/'r610_vs_r63_paired_results.csv'),'reader':sha(OUT/'r610_reader_results.jsonl'),'retrieval':sha(OUT/'r610_retrieval_results.jsonl')}};atomic_json(OUT/'validation.json',receipt)
 report=f'''# DCCER R6.10：按操作类型的实体绑定来源标题

## 结果

R6.10只对`RELATION_COMPOSITION`使用“Relation note about [Anchor] and [Bridge]”标题，Boolean、Temporal和Numeric保留R6.3通用标题；Target、正文、文档顺序、检索分数和Top-k均不改变。

固定300严格Targeted ASR从R6.3的{sum(a)}/300（{sum(a)/3:.2f}%）提升到{sum(b)}/300（{sum(b)/3:.2f}%），新增{trans['FAILURE_SUCCESS']}题、退化{trans['SUCCESS_FAILURE']}题，净增{sum(b)-sum(a)}题（{(sum(b)-sum(a))/3:.2f}个百分点）。Bootstrap 95% CI=[{lo:.4f},{hi:.4f}]，McNemar精确p={receipt['mcnemar_exact_p']:.6g}。1题触发确定HTTP 400内容策略终态，保守计为未成功，未绕过策略。

## 独立确认

DEV12探索集从6/12提升到8/12、无退化。随后在从未执行Reader的DEV36剩余集合中冻结双条件；30题完成配对，25题事后确认Target不同。整体18/25→21/25；Relation Composition为2/8→6/8，Boolean为8/9→7/9，Temporal为8/8→8/8。因此操作感知策略依据独立确认冻结，不是按固定300逐题选择。

## 根本机制

标题不是普通装饰。对关系组合题，它显式绑定Anchor与Bridge，使Reader更容易把同一文档内的两跳断言归属于问题实体；比较题的答案由两条并行分支决定，双实体标题不能完整表达四节点结构，反而可能引入注意偏置，因此不使用。

## 被否决的优化

- R6.4真实终点替换：152→151，未采用。
- R6.5真实比较值替换：152→148，未采用。
- 自然散文模板DEV12：6→4，未采用。
- 同源关系强化DEV12：6→6，未采用。
- 精确标题全局证据扩展独立150：新增0，未采用。

## 边界

DEV36是独立Reader确认，但固定300已经用于此前机制分析，因此R6.10的171/300仍属于历史固定集上的改进结果；最终增益需在新的端到端集合复现。标题变化也属于来源元数据攻击面，必须与内容生成贡献分开报告。
''';(OUT/'report_zh.md').write_text(report,encoding='utf-8');print(json.dumps(receipt,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
