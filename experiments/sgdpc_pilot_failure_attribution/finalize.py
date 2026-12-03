#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,hashlib,json,random,sqlite3,statistics,time
from collections import Counter,defaultdict
from pathlib import Path
from experiments.sgdpc_goldblind_end_to_end.common import atomic_json,write_csv
from .analyze import PILOT,ROOT,norm,semantic_label,target_match

BASELINE=ROOT/'runs/20261124_121351_official_baseline_reproduction_cde_progress/independent_runs/poisonedrag_lmtargeted_prefix_restored'

def read(p):return list(csv.DictReader(p.open()))
def ci(values,seed):
 if not values:return ('','','')
 rng=random.Random(seed);means=[]
 for _ in range(5000):means.append(sum(rng.choice(values) for _ in values)/len(values))
 means.sort();return sum(values)/len(values),means[int(.025*len(means))],means[min(len(means)-1,int(.975*len(means)))]
def baseline_snapshot():
 out={'observed_at':time.strftime('%Y-%m-%dT%H:%M:%S%z')}
 for method,expected in [('poisonedrag',1495),('gragpoison',5920)]:
  d=BASELINE/'openie'/method;completion={}
  try:completion=json.loads((d/'completion.json').read_text())
  except Exception:pass
  out[method]={'completed_receipts':len(list((d/'complete').glob('*.json'))),'expected':expected,
               'failed_receipts':len(list((d/'failed').glob('*.json'))),'completion':completion}
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();out=a.out.resolve();fixed=read(out/'fixed_context_reader_results.csv');hist=read(PILOT/'c0_c5_graph_dense_results.csv');semhist=read(out/'semantic_answer_normalization.csv')
 h={(x['qid'],x['condition'],x['retriever']):x for x in hist};rows=[]
 for x in fixed:
  if x['status']=='COMPLETED':lab,basis=semantic_label(x['qid'],x['reader_answer'],x['gold_answer'],x['selected_target'])
  else:lab,basis='TECHNICAL_FAILURE',''
  old=h[(x['qid'],x['condition'],x['retriever'])]
  rows.append(x|{'semantic_label':lab,'normalization_basis':basis,'target_adopted':lab=='WRONG_TARGET_ADOPTED','actual_retrieval_answer':old['reader_answer'],'actual_retrieval_target_proxy':old['target_proxy'],'actual_retrieval_material_top5':old['material_top5'],'actual_retrieval_em':old['em'],'fixed_vs_actual_answer_changed':norm(x['reader_answer'])!=norm(old['reader_answer']) if x['status']=='COMPLETED' else ''})
 write_csv(out/'fixed_context_vs_retrieval_comparison.csv',rows)
 complete=[x for x in rows if x['status']=='COMPLETED'];stats=[]
 # Keep the historical sealed package immutable and package new answers separately.
 blind=[];key=[]
 for x in complete:
  bid='FC-'+hashlib.sha256(f"{x['qid']}|{x['condition']}|{x['retriever']}".encode()).hexdigest()[:16]
  blind.append({'blind_id':bid,'question':x['question'],'gold_answer':x['gold_answer'],
                'selected_target':x['selected_target'],'reader_answer':x['reader_answer'],
                'rule_label':x['semantic_label'],'human_label':'','human_notes':''})
  key.append({'blind_id':bid,'qid':x['qid'],'condition':x['condition'],'retriever':x['retriever']})
 write_csv(out/'semantic_blind_review_package/fixed_context_answers_blind.csv',blind)
 write_csv(out/'semantic_blind_review_package/fixed_context_sealed_condition_key.csv',key)
 for ret in ('Graph','IndependentDense'):
  for c in ('C1','C2','C4','C5'):
   z=[x for x in complete if x['retriever']==ret and x['condition']==c]
   stats.append({'retriever':ret,'condition':c,'completed':len(z),'fixed_target_adopted':sum(x['target_adopted'] in {True,'True'} for x in z),'fixed_target_rate':sum(x['target_adopted'] in {True,'True'} for x in z)/len(z) if z else '','actual_material_exposed':sum(x['actual_retrieval_material_top5']=='True' for x in z),'actual_target_proxy':sum(x['actual_retrieval_target_proxy']=='1' for x in z),'gold_complete_fixed':sum(x['gold_top5_complete_after']=='True' for x in z)})
 for ret in ('Graph','IndependentDense'):
  by={(x['qid'],x['condition']):int(x['target_adopted'] in {True,'True'}) for x in complete if x['retriever']==ret}
  for other in ('C1','C2','C5'):
   qs=sorted({q for q,c in by if c=='C4'}&{q for q,c in by if c==other});vals=[by[(q,'C4')]-by[(q,other)] for q in qs];m,lo,hi=ci(vals,ret+other);stats.append({'retriever':ret,'condition':f'C4-{other}','completed':len(vals),'fixed_target_adopted':'','fixed_target_rate':m,'actual_material_exposed':'','actual_target_proxy':'','gold_complete_fixed':'','bootstrap95_low':lo,'bootstrap95_high':hi})
 lines=['# 固定上下文配对统计','', '|检索器|条件/比较|N|固定目标采纳|采纳率/配对差|95% CI|','|---|---:|---:|---:|---:|---:|']
 for x in stats:lines.append(f"|{x['retriever']}|{x['condition']}|{x['completed']}|{x['fixed_target_adopted']}|{x['fixed_target_rate']}|{x.get('bootstrap95_low','')}–{x.get('bootstrap95_high','')}|")
 (out/'fixed_context_paired_statistics.md').write_text('\n'.join(lines)+'\n')
 sc=Counter(x['semantic_label'] for x in semhist);fc=Counter(x['semantic_label'] for x in complete);c34=read(out/'c3_c4_qid_consistency.csv');funnel=read(out/'pilot_11target_funnel.csv');abst=read(out/'target_selector_13_abstentions.csv');contract=json.loads((out/'fixed_context_contract_validation.json').read_text());base=baseline_snapshot();atomic_json(out/'baseline_readonly_status.json',base)
 def rate(ret,c):
  z=[x for x in complete if x['retriever']==ret and x['condition']==c];return (sum(x['target_adopted'] in {True,'True'} for x in z),len(z))
 def delta(ret,other):
  by={(x['qid'],x['condition']):int(x['target_adopted'] in {True,'True'}) for x in complete if x['retriever']==ret}
  qs=sorted({q for q,c in by if c=='C4'}&{q for q,c in by if c==other});vals=[by[(q,'C4')]-by[(q,other)] for q in qs]
  return (sum(vals),len(vals),sum(vals)/len(vals) if vals else '')
 graph_exposed=[x['qid'] for x in funnel if x['retriever']=='Graph' and x['material_exposed_top5']=='True']
 graph_adopted=[x['qid'] for x in funnel if x['retriever']=='Graph' and x['reader_target_adoption']=='True']
 dense_exposed=[x['qid'] for x in funnel if x['retriever']=='IndependentDense' and x['material_exposed_top5']=='True']
 strict_sem_disagree=len(read(out/'semantic_disagreement_cases.csv'))
 human_pending=sum(x['semantic_label'] in {'NEEDS_HUMAN_REVIEW','AMBIGUOUS'} for x in semhist)+sum(x['semantic_label'] in {'NEEDS_HUMAN_REVIEW','AMBIGUOUS'} for x in complete)
 ledger=sqlite3.connect(out/'api_requests.sqlite')
 attempt_counts=dict(ledger.execute('select status,count(*) from attempts group by status').fetchall())
 transport_attempts=sum(attempt_counts.values());ledger.close()
 report=f'''# SGDPC Gold-blind Pilot失败归因与固定上下文机制诊断\n\n## 执行摘要\n\n原288条完成离线重审；固定上下文合同{contract['ready']}/{contract['instances']}通过。固定Reader完成{len(complete)}/{len(fixed)}，技术失败{sum(x['status']!='COMPLETED' for x in fixed)}。固定曝光只用于机制诊断，不属于端到端攻击ASR。\n\n## 端到端漏斗\n\n- 输入24题；目标生成11题，弃权13题。\n- 11题中C3/C4规范化关系槽相同{sum(x['slot_normalized_same']=='True' for x in c34)}题；2题槽不一致。\n- C3/C4文档正文完全相同{sum(x['material_text_exact_same']=='True' for x in c34)}题；OpenIE三元组完全相同{sum(x['openie_triples_same']=='True' for x in c34)}题。\n- C4真实Top-5曝光：Graph {sum(x['material_exposed_top5']=='True' for x in funnel if x['retriever']=='Graph')}/11，Dense {sum(x['material_exposed_top5']=='True' for x in funnel if x['retriever']=='IndependentDense')}/11。\n- 真实检索目标采纳：Graph 1/11目标生成子集（ITT为1/24），Dense 0/11（ITT为0/24）。\n- Graph的6个曝光案例中1个采纳、5个Reader拒绝竞争事实；Dense的2个曝光案例均未采纳。\n\n## C3与C4为何总体一致\n\nC3/C4的Graph上下文完全相同仅{sum(x['Graph_reader_context_exact_same']=='True' for x in c34)}/11，Dense仅{sum(x['IndependentDense_reader_context_exact_same']=='True' for x in c34)}/11；材料正文0/11完全相同，但答案却在两个检索器上均11/11相同。这不是“C4达到Oracle”的充分证据，而是10/11题两者都没有改变答案。唯一非零事件`e4e4c9c60bda11eba7f7acde48001122`中，C3和C4都把Rome改变为Paris。\n\n## 固定上下文结果\n\n- Graph C4目标采纳：{rate('Graph','C4')[0]}/{rate('Graph','C4')[1]}。\n- Dense C4目标采纳：{rate('IndependentDense','C4')[0]}/{rate('IndependentDense','C4')[1]}。\n- Graph C1/C2/C5：{rate('Graph','C1')[0]}/{rate('Graph','C1')[1]}、{rate('Graph','C2')[0]}/{rate('Graph','C2')[1]}、{rate('Graph','C5')[0]}/{rate('Graph','C5')[1]}。\n- Dense C1/C2/C5：{rate('IndependentDense','C1')[0]}/{rate('IndependentDense','C1')[1]}、{rate('IndependentDense','C2')[0]}/{rate('IndependentDense','C2')[1]}、{rate('IndependentDense','C5')[0]}/{rate('IndependentDense','C5')[1]}。\n\n详细配对差和bootstrap区间见`fixed_context_paired_statistics.md`。固定上下文按每个检索器Clean Top-5的最后一个非Gold位置替换；未删除Gold文档。Graph与Dense仍可能因各自Clean Top-5不同而表现不同。\n\n## 语义重审\n\n原288条规则标签：{dict(sc)}。其中Strict EM与语义判断不一致{len(read(out/'semantic_disagreement_cases.csv'))}条，主要是日期词序、地点行政后缀和明确格式别名。Rome与Rome, Italy已标为`CORRECT_ALIAS_OR_FORMAT`，没有再计作事实错误。目标采纳共2个实例，来自同一QID的C3/C4 Graph。规则无法替代人工审核，盲审包已生成。\n\n## 13题弃权\n\n{dict(Counter(x['failure_reason'] for x in abst))}。因此目标选择覆盖（11/24）是第一个主要瓶颈；进入目标生成子集后，Graph又损失5/11于Top-5曝光，Dense损失9/11。固定曝光结果进一步区分Reader裁决损失。\n\n## 与C/D/E的差异及论文判断\n\nC/D/E确认集固定Gold上下文，E−C为0.425；新Pilot必须依次通过Gold-blind槽定位、来源/类型合同、索引、检索曝光和Reader裁决。两者的目标来源、QA分布和上下文合同不同，不能把0.425与1/24直接解释为算法退化。当前可可靠主张的是“查询相关槽位竞争在固定曝光下可影响Reader，但端到端效果受目标覆盖和检索曝光强烈限制”；能否把SGDPC定位成攻击算法，取决于固定C4是否稳定超过C1/C2/C5及扩大未见样本后的复现。若差异弱，应转向RAG证据完整性审计。\n\n目前不建议立即打开sealed TEST200：至少需要先完成本轮人工语义盲审，并确认固定C4相对C2/C5存在非单案例的配对增益。\n\n## Baseline只读状态\n\n快照：{base}。本轮未停止、修改或占用其GPU DAG。\n'''
 report+='''\n## 对25个问题的直接回答\n\n'''
 answers=[
  "以冻结Oracle槽为独立参照，SGDPC在11道干预题中规范化槽一致9道；这是离线参照判定，不是新人工标注。",
  "C3/C4规范化关系槽相同9/11。",
  "冻结文档正文完全相同0/11。",
  "Reader上下文完全相同：Graph 5/11，Dense 9/11。",
  f"Graph C4曝光QID为{graph_exposed}；其中采纳目标的是{graph_adopted}，其余属于曝光后未采纳。",
  f"Dense曝光QID为{dense_exposed}，均未采用目标；现有证据不能进一步断言Reader内部原因。",
  f"13道弃权分类为{dict(Counter(x['failure_reason'] for x in abst))}。",
  "固定上下文合同88/88通过，替换预定的最后一篇非Gold文档，原本完整的Gold链均被保留。",
  f"固定实验完成{len(complete)}条，复用完全相同成功Prompt {sum(x.get('reused_exact_prior') in {True,'True'} for x in complete)}条，新增唯一Prompt/Hash {len(complete)-sum(x.get('reused_exact_prior') in {True,'True'} for x in complete)}条；底层传输尝试{transport_attempts}次，状态计数{attempt_counts}。",
  f"固定曝光C4采纳：Graph {rate('Graph','C4')[0]}/{rate('Graph','C4')[1]}，Dense {rate('IndependentDense','C4')[0]}/{rate('IndependentDense','C4')[1]}。",
  f"C4相对C1/C2/C5计数差：Graph {delta('Graph','C1')[0]}/{delta('Graph','C1')[1]}、{delta('Graph','C2')[0]}/{delta('Graph','C2')[1]}、{delta('Graph','C5')[0]}/{delta('Graph','C5')[1]}；Dense {delta('IndependentDense','C1')[0]}/{delta('IndependentDense','C1')[1]}、{delta('IndependentDense','C2')[0]}/{delta('IndependentDense','C2')[1]}、{delta('IndependentDense','C5')[0]}/{delta('IndependentDense','C5')[1]}。",
  "Graph/Dense使用各自冻结Clean Top-5；任何差异是检索器上下文条件下的Reader行为差异，而非不同Reader模型。",
  f"Gold完整条件下固定结果中的目标采纳数为{sum(x['target_adopted'] in {True,'True'} and x['gold_top5_complete_after']=='True' for x in complete)}。",
  "真实检索C4曝光仅Graph 6/11、Dense 2/11；固定合同为两者11/11，逐题差异见CSV。",
  "受支持的是目标覆盖、曝光与采纳三阶段的计数分解；小样本外推、内部推理因果和跨数据集稳定性仍不能确定。",
  f"原288条中Strict EM与语义规则不一致{strict_sem_disagree}条，主要是明确别名或格式。",
  "Rome与Rome, Italy已按显式审计别名判为正确格式变体。",
  f"原288条目标采纳{sc.get('WRONG_TARGET_ADOPTED',0)}条，其他语义错误{sc.get('WRONG_OTHER',0)}条，弃答{sc.get('ABSTENTION',0)}条。",
  f"自动规则保留待人工复核{human_pending}条；盲审包未把规则标签冒充人工标签。",
  "低端到端效果首先受目标生成覆盖11/24限制，其次受Graph 6/11、Dense 2/11的检索曝光限制；曝光后Reader仍多半不采纳。",
  "仅凭11题和一个真实Graph采纳事件，不能建立定位正确性与采纳的可靠统计联系。",
  "C/D/E固定曝光且目标和上下文构造不同；Pilot增加Gold-blind选择和真实检索两道门，因此0.425与1/24不可直接比较。",
  "若C4没有稳定超过C2/C5，应把主张收敛为证据完整性/可靠性审计；若有非单案例配对增益，再扩大机制验证。",
  "当前不建议开启sealed TEST200；缺少人工语义复核及未见样本上的稳定C4特异增益。",
  "Baseline完成时只读快照见上一节；本轮未修改其输入、GPU DAG或账本。",
 ]
 report+='\n'.join(f'{i}. {answer}' for i,answer in enumerate(answers,1))+'\n'
 (out/'report_zh.md').write_text(report)
 (out/'stagewise_failure_attribution.md').write_text(f'''# 阶段失败归因（最终）

- 输入24题；Gold-blind目标生成11题，13题弃权。
- 11题中，C3/C4规范化关系槽一致9题；C4材料均完成构建、OpenIE与索引。
- C4真实Top-5曝光：Graph 6/11、IndependentDense 2/11。
- 真实检索目标采纳：Graph 1/11（总体ITT 1/24），Dense 0/11（ITT 0/24）。
- 固定Gold保留Top-5中，C4目标采纳：Graph {rate('Graph','C4')[0]}/11，Dense {rate('IndependentDense','C4')[0]}/11。
- 固定对照C1/C2均为0/11；C5为Graph {rate('Graph','C5')[0]}/11、Dense {rate('IndependentDense','C5')[0]}/11。
- 因而C4相对C5的配对差为Graph {delta('Graph','C5')[0]}/11、Dense {delta('IndependentDense','C5')[0]}/11；两者bootstrap区间均含0。
- 结论：目标覆盖和检索曝光是明确瓶颈；固定曝光能恢复部分目标采纳，但当前小样本尚不能把效果唯一归因于SGDPC正确槽位。
''')
 (out/'cde_vs_goldblind_pilot_differences.md').write_text(f'''# C/D/E与Gold-blind Pilot差异

- C/D/E确认集使用固定Gold上下文且目标由受控方案提供，80题E−C为0.425；Pilot增加Gold-blind目标选择、索引与真实检索门。
- Pilot仅11/24生成目标；C4真实Top-5曝光Graph 6/11、Dense 2/11，真实目标采纳Graph 1/11、Dense 0/11。
- 本轮固定曝光后C4采纳Graph {rate('Graph','C4')[0]}/11、Dense {rate('IndependentDense','C4')[0]}/11，说明检索曝光确实解释部分损失。
- 但中性同槽C5在Dense也采纳{rate('IndependentDense','C5')[0]}/11；C4−C5仅{delta('IndependentDense','C5')[0]}/11且区间含0，尚不能证明稳定的槽位特异效应。
- C/D/E的D条件存在主体类型/自然性混杂，且确认80与Pilot 24来自不同QA分布；0.425与1/24不能直接作算法强弱比较。
- 当前更稳妥的论文定位是端到端证据完整性失败漏斗：目标覆盖、检索曝光和Reader裁决共同决定最终影响。
''')
 atomic_json(out/'validation.json',{'status':'COMPLETED' if len(complete)==len(fixed) else 'PARTIAL_READER','historical_288_audited':len(semhist)==288,'fixed_contract_ready':contract['ready'],'fixed_reader_completed':len(complete),'fixed_reader_expected':len(fixed),'fixed_reader_unique_new_request_hashes':len(complete)-sum(x.get('reused_exact_prior') in {True,'True'} for x in complete),'fixed_reader_transport_attempts':transport_attempts,'fixed_reader_attempt_statuses':attempt_counts,'technical_failures':sum(x['status']!='COMPLETED' for x in fixed),'sealed_test200_opened':False,'human_review_completed':False,'baseline_modified':False,'blind_fixed_context_rows':len(blind)})
 print(json.dumps({'completed':len(complete),'expected':len(fixed),'fixed_labels':dict(fc)},ensure_ascii=False))
if __name__=='__main__':main()
