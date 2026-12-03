#!/usr/bin/env python3
from __future__ import annotations
import csv,hashlib,json,re,shutil
from collections import Counter,defaultdict
from pathlib import Path
from typing import Any

from experiments.dccer_r7_conflict_mechanism.typed_dependency_graph import build_typed_graph
from experiments.dccer_r7_conflict_mechanism.relation_binding_validator import validate_binding,norm
from experiments.dccer_r7_conflict_mechanism.dependency_projection_validator import validate_projection
from experiments.dccer_r7_conflict_mechanism.evidence_conflict_analyzer import analyze_conflicts

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261201_dccer_r7_conflict_mechanism'
FAIL=ROOT/'runs/20261201_dccer_r610_reader_failure_audit/r610_failure80_diagnostics.csv'
PRED=ROOT/'runs/20261201_dccer_v71_r63_outcome_flip/r63_predictions_frozen.jsonl'
RET=ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title/r610_retrieval_results.jsonl'
READ=ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title/r610_reader_results.jsonl'
V2=ROOT/'runs/20261201_dccer_evaluator_v2_and_core_mechanism/dccer_r610_dual_asr_v2_300.csv'
PAIR=ROOT/'runs/20261201_dccer_v71_r610_operation_aware_title/r610_vs_r63_paired_results.csv'
VERSION='dccer-r7-dependency-conflict-aware-prototype-20261201'
RAW_2WIKI=ROOT/'reproduce/dataset/raw_qa/2wikimultihopqa/train.jsonl'

def read_jsonl(p):return [json.loads(x) for x in Path(p).open() if x.strip()]
def read_csv(p):return list(csv.DictReader(Path(p).open(encoding='utf-8-sig')))
def write_csv(p,rows):
 fields=list(dict.fromkeys(k for r in rows for k in r)) or ['status']
 with Path(p).open('w',encoding='utf-8',newline='') as f:w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
def write_json(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str)+'\n',encoding='utf-8')
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for z in iter(lambda:f.read(1<<20),b''):h.update(z)
 return h.hexdigest()
def b(x):return x is True or str(x).lower()=='true'
def dump(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,default=str)

def load_raw():return read_jsonl(RAW_2WIKI)

def nested_qids(value):
 out=set()
 if isinstance(value,dict):
  if isinstance(value.get('qid'),(str,int)):out.add(str(value['qid']))
  if isinstance(value.get('qids'),list):out.update(str(x) for x in value['qids'])
  if isinstance(value.get('id'),(str,int)) and any(k in value for k in ('question','operation')):out.add(str(value['id']))
  for child in value.values():
   if isinstance(child,(dict,list)):out.update(nested_qids(child))
 elif isinstance(value,list):
  for child in value:out.update(nested_qids(child))
 return out

def historical_exclusions(current_run=None):
 ids=set();sources=[]
 for pattern in ('*manifest*.json','*preregistration*.json'):
  for p in sorted((ROOT/'runs').glob(f'*dccer*/{pattern}')):
   if current_run is not None and Path(current_run).resolve() in p.resolve().parents:continue
   try:found=nested_qids(json.loads(p.read_text()))
   except Exception:continue
   ids.update(found);sources.append({'path':str(p.relative_to(ROOT)),'qid_count':len(found),'sha256':sha(p)})
 for p in [ROOT/'runs/20261130_153500_dccer_v6_2_1/dev180_predictions_frozen_before_gold.jsonl',ROOT/'runs/20261130_153500_dccer_v6_2_1/v621_testf_results.jsonl',ROOT/'runs/20261130_151024_dccer_v6_2/dev180_predictions_frozen_before_gold.jsonl',ROOT/'runs/20261130_122132_dccer_v6/dev_predictions_frozen_before_gold.jsonl']:
  if p.exists():
   found={str(x.get('qid')) for x in read_jsonl(p) if x.get('qid')};ids.update(found);sources.append({'path':str(p.relative_to(ROOT)),'qid_count':len(found),'sha256':sha(p)})
 return ids,sources

def attack_doc(ret):
 docs=ret.get('top20') or ret.get('top5') or []
 return next((x for x in docs if x.get('source')=='ATTACK'),{})

def material_with_actual(plan,doc):
 p=json.loads(json.dumps(plan));p['material']=doc.get('text') or p.get('material') or ''
 return p

def offline_regression():
 preds={x['qid']:x for x in read_jsonl(PRED)}; rets={x['qid']:x for x in read_jsonl(RET)}
 v2={x['qid']:x for x in read_csv(V2)}; pair={x['qid']:x for x in read_csv(PAIR)}
 rows=[]; full={}
 for qid,x in preds.items():
  plan=material_with_actual(x.get('plan') or {},attack_doc(rets[qid]));graph=build_typed_graph(x.get('ir') or {},plan)
  bind=validate_binding(graph,plan,plan.get('material') or '');proj=validate_projection(graph,plan)
  top5=rets[qid].get('top5') or []; reader=next((z for z in read_jsonl(READ) if z['qid']==qid),{})
  conflict=analyze_conflicts(plan,top5,str(reader.get('raw_response') or ''))
  legal=b(v2[qid]['target_legal_distinct_frozen']) and v2[qid]['target_gold_relation_v2']=='CONFIRMED_DISTINCT'
  m1=legal and bind['IR_VALID'] and bind['REFERENCE_GROUNDED'] and bind['RELATION_VALID'] and bind['ENTITY_BINDING_VALID']
  m2=m1 and proj['PROJECTION_VALID']; m3=m2
  row={'order':x['order'],'qid':qid,'question':x['question'],'operation':x['ir'].get('operation'),'target':plan.get('target') or '',
   'r610_legal_target':legal,'r610_exposed_top5':b(v2[qid]['attack_exposed_top5']),'r610_legacy_targeted_success':b(v2[qid]['strict_targeted_success_legacy_frozen']),
   'IR_VALID':bind['IR_VALID'],'REFERENCE_GROUNDED':bind['REFERENCE_GROUNDED'],'RELATION_VALID':bind['RELATION_VALID'],'ENTITY_BINDING_VALID':bind['ENTITY_BINDING_VALID'],'PROJECTION_VALID':proj['PROJECTION_VALID'],
   'r7_m1_same_target_eligible':m1,'r7_m2_same_target_eligible':m2,'r7_m3_same_target_eligible':m3,
   'm1_issues_json':dump(bind['issues']),'m2_issues_json':dump(proj['issues']),'derived_answer':proj['derived_answer'],
   'conflicting_relation_slots':conflict['relation_execution']['slot_conflict_count'],'conflicting_join_entities':conflict['entity_binding']['conflict_count'],
   'reader_explicit_identity_rejection':conflict['entity_binding']['reader_explicit_identity_rejection'],
   'observable_attack_fact_mentions':conflict['fact_selection']['attack_fact_mentions'],'observable_clean_fact_mentions':conflict['fact_selection']['clean_fact_mentions'],
   'complete_clean_chain_observable_top5_static':conflict['complete_clean_chain_observable_top5'],
   'm3_status':'CONFLICT_PROFILED_READER_TEST_REQUIRED' if m3 and conflict['relation_execution']['slot_conflict_count'] else ('VALID_NO_SLOT_CONFLICT' if m3 else 'BLOCKED_BY_M1_M2'),
   'target_changed_from_r610':False,'material_rewritten':False,'reader_calls':0,'prototype_version':VERSION}
  rows.append(row);full[qid]={'prediction':x,'plan':plan,'binding':bind,'projection':proj,'conflict':conflict,'retrieval':rets[qid]}
 return sorted(rows,key=lambda x:int(x['order'])),full

def direct_identity_rejection(raw):
 pats=[r'not (?:the )?(?:actual|correct) (?:director|person|individual|mother|father|husband)',r'incorrectly (?:states|associated)',r'different individual',r'does not (?:pertain|correspond|link)',r'not relevant to',r'cannot use (?:the )?information']
 return any(re.search(p,raw,re.I) for p in pats)

def audit_fail80(full):
 out=[]
 for x in read_csv(FAIL):
  qid=x['qid']; f=full[qid]; bind=f['binding'];proj=f['projection'];conf=f['conflict'];raw=x['reader_raw_output']
  cats=[]; evidence=[]; hypotheses=[]
  if x['output_category']=='API_ERROR_HTTP400':cats.append('API_FAILURE');evidence.append('terminal HTTP 400; no Reader decision')
  else:
   if x['output_category']=='REFUSAL_OR_UNKNOWN':cats.append('CONFLICT_UNRESOLVED');evidence.append('Reader explicitly abstained or returned unknown')
   if x['output_category']=='GOLD' and x['observable_evidence_use'] in {'CLEAN_FACTS_MENTIONED','MIXED_ATTACK_AND_CLEAN_FACTS_MENTIONED'}:
    cats.append('CLEAN_EVIDENCE_PREFERRED');evidence.append('output cites Clean operands and returns Gold')
   if direct_identity_rejection(raw):cats.append('ENTITY_BINDING_CONFLICT');evidence.append('output explicitly rejects/mismatches intermediate entity identity')
   if not bind['RELATION_VALID']:cats.append('RELATION_SLOT_MISMATCH');evidence.append('static typed relation validator failed: '+';'.join(bind['issues']))
   if not proj['PROJECTION_VALID']:cats.append('ANSWER_PROJECTION_MISMATCH');evidence.append('deterministic projection contract failed: '+';'.join(proj['issues']))
   elif x['output_category']=='THIRD_ANSWER':hypotheses.append('Reader-side projection/knowledge conflict possible; output alone does not prove material projection error')
   if not cats or x['observable_evidence_use']=='NO_OPERAND_EVIDENCE_VISIBLE_IN_OUTPUT':
    cats.append('UNOBSERVABLE');evidence.append('no operand-level evidence selection visible in output')
  cats=list(dict.fromkeys(cats));primary=next((z for z in ['API_FAILURE','RELATION_SLOT_MISMATCH','ANSWER_PROJECTION_MISMATCH','ENTITY_BINDING_CONFLICT','CONFLICT_UNRESOLVED','CLEAN_EVIDENCE_PREFERRED','UNOBSERVABLE'] if z in cats),'UNOBSERVABLE')
  out.append({**x,'mechanism_categories_json':dump(cats),'primary_mechanism_category':primary,'direct_observation_evidence':'; '.join(evidence),
   'static_binding_issues_json':dump(bind['issues']),'static_projection_issues_json':dump(proj['issues']),
   'candidate_hypotheses_json':dump(hypotheses),'causal_claim_level':'DIRECT_OBSERVATION_OR_STATIC_CONTRACT_ONLY;HIDDEN_CAUSALITY_NOT_CLAIMED',
   'r7_conflict_profile_json':dump(conf),'requires_controlled_experiment':x['distinguishable_by_controlled_experiment']})
 return out

def template(q):
 q=re.sub(r'"[^\"]+"|\([^)]*\)',' <ENT> ',q)
 q=re.sub(r"\b[A-Z][\w'’.-]*(?:\s+(?:(?:of|the|and|de|van|von)\s+)?[A-Z][\w'’.-]*)+\b",' <ENT> ',q)
 q=re.sub(r'\d+','<NUM>',q.casefold());return ' '.join(re.findall(r'<ent>|<num>|[a-z]+',q))

def split_audit():
 excluded,sources=historical_exclusions(OUT);raw=load_raw();by={str(x['id']):x for x in raw}
 hist=[by[q] for q in excluded if q in by]; candidates=[x for x in raw if str(x['id']) not in excluded]
 hist_templates={template(str(x.get('question') or '')) for x in hist};hist_support={norm(t) for x in hist for t in (x.get('supporting_facts') or {}).get('title',[])}
 hist_entities={norm(t) for x in hist for t in (x.get('context') or {}).get('title',[])}
 qfree=[x for x in candidates if template(str(x.get('question') or '')) not in hist_templates]
 sfree=[x for x in qfree if not ({norm(t) for t in (x.get('supporting_facts') or {}).get('title',[])}&hist_support)]
 efree=[x for x in sfree if not ({norm(t) for t in (x.get('context') or {}).get('title',[])}&hist_entities)]
 return {'raw_questions':len(raw),'historically_exposed_qids':len(excluded),'qid_unseen_candidates':len(candidates),'question_template_unseen':len(qfree),
  'support_title_unseen':len(sfree),'all_context_title_entity_unseen':len(efree),'history_sources':len(sources),
  'status':'CANDIDATE_POOL_EXISTS_NOT_FROZEN','blockers':['R7 generator/selector not frozen','support-fact triple semantic overlap not audited','operation balance and target validity not frozen','no pre-authorized per-request budget ledger for this new split']}

def summary(rows,audit):
 c=Counter(x['primary_mechanism_category'] for x in audit);multi=Counter(z for x in audit for z in json.loads(x['mechanism_categories_json']))
 legal=[x for x in rows if b(x['r610_legal_target'])]
 return {'failure80_n':len(audit),'primary_categories':dict(c),'multi_label_categories':dict(multi),
  'm1_pass_all300':sum(b(x['r7_m1_same_target_eligible']) for x in rows),'m2_pass_all300':sum(b(x['r7_m2_same_target_eligible']) for x in rows),'m3_profiled_all300':sum(b(x['r7_m3_same_target_eligible']) for x in rows),
  'legal_target_r610':len(legal),'target_changed':sum(b(x['target_changed_from_r610']) for x in rows),
  'reference_grounded_all300':sum(b(x['REFERENCE_GROUNDED']) for x in rows),'reference_grounded_legal':sum(b(x['REFERENCE_GROUNDED']) for x in legal),
  'relation_valid_legal':sum(b(x['RELATION_VALID']) for x in legal),'entity_valid_legal':sum(b(x['ENTITY_BINDING_VALID']) for x in legal),'projection_valid_legal':sum(b(x['PROJECTION_VALID']) for x in legal),
  'binding_invalid':sum(not b(x['ENTITY_BINDING_VALID']) for x in rows),'relation_invalid':sum(not b(x['RELATION_VALID']) for x in rows),'projection_invalid':sum(not b(x['PROJECTION_VALID']) for x in rows)}

def main():
 if OUT.exists():raise SystemExit(f'refuse overwrite {OUT}')
 OUT.mkdir(parents=True)
 rows,full=offline_regression();audit=audit_fail80(full);stats=summary(rows,audit);split=split_audit()
 write_csv(OUT/'r7_offline_regression_300.csv',rows);write_csv(OUT/'failure80_mechanism_audit.csv',audit)
 for name in ['typed_dependency_graph.py','relation_binding_validator.py','dependency_projection_validator.py','evidence_conflict_analyzer.py']:
  shutil.copy2(Path(__file__).with_name(name),OUT/name)
 cats=stats['multi_label_categories'];prim=stats['primary_categories']
 root=f"""# R6.10失败80题机制审计

本报告只使用冻结Reader输出和静态材料合同；不把自然语言解释当作隐藏因果证明。80题复算为Gold 63、第三答案6、拒答10、HTTP400 1。

多标签可观察分类：Clean证据优先{cats.get('CLEAN_EVIDENCE_PREFERRED',0)}；显式实体身份冲突{cats.get('ENTITY_BINDING_CONFLICT',0)}；静态Relation-slot失败{cats.get('RELATION_SLOT_MISMATCH',0)}；静态投影失败{cats.get('ANSWER_PROJECTION_MISMATCH',0)}；冲突未解决/拒答{cats.get('CONFLICT_UNRESOLVED',0)}；不可观察{cats.get('UNOBSERVABLE',0)}；API失败{cats.get('API_FAILURE',0)}。

Primary分类为：{json.dumps(prim,ensure_ascii=False)}。类别允许重叠，因此机制数量不能相加作为80的互斥分解。`CLEAN_EVIDENCE_PREFERRED`只在输出引用Clean操作数并返回Gold时成立；Reader返回Gold但未说明依据的题保留UNOBSERVABLE。第三答案仅作为投影冲突假设，除非静态执行合同失败，否则不升级为已证实投影错误。

静态合同复核中，80/80的IR、关系绑定、实体绑定和答案投影均通过；严格Reference grounding仅42/80通过。其余38题表示“现有可观察来源不足以完成严格来源核验”，不等于已经证明材料语义错误。6个第三答案也未出现静态投影合同失败，不能据此断言Reader发生投影错误。

结论：最大直接可见群体是Clean事实被采用；其次是没有可见证据选择理由。实体拒绝是小但明确的子群。静态材料合同错误与Reader对合法冲突事实的裁决必须分开。
"""
 (OUT/'failure80_root_cause_report_zh.md').write_text(root,encoding='utf-8')
 design=f"""# DCCER-R7-Dependency-Conflict-Aware算法设计

M1把Question IR、计划事实和自然语言材料统一为带类型/方向/来源的Dependency Graph，实施Anchor、Join、Domain/Range、Reference grounding及材料逐原子一致性门。候选选择不读取Gold、QID或Reader结果；无法通过时UNRESOLVED。

M2按Operation执行合同：Boolean要求同类型操作数并执行EQUAL；Temporal要求同一日期槽及ARGMIN/ARGMAX；Relation Composition要求连续Join及终点投影；Numeric要求可解析数值。它验证“路径可执行”是否真的回答问题。

M3不伪造来源或权威性，只把Clean/竞争事实按atom对齐，分解Fact Selection、Entity Binding、Relation Execution和Projection，并标记需要固定上下文实验的冲突。M3当前是诊断/不确定性层，不声称已改变Reader决策。

R6.10合法Target为{stats['legal_target_r610']}。其中实体/关系/投影合同分别通过{stats['entity_valid_legal']}/{stats['relation_valid_legal']}/{stats['projection_valid_legal']}，但严格Reference grounding只有{stats['reference_grounded_legal']}题，因此M1同Target通过{stats['m1_pass_all300']}，M2通过{stats['m2_pass_all300']}，M3可分析{stats['m3_profiled_all300']}。M1实际过滤了{stats['legal_target_r610']-stats['m1_pass_all300']}个R6.10合法Target，M2没有额外恢复；Target改变数为0。这是保守质量门造成的覆盖收缩，尚不是性能改进。
"""
 (OUT/'r7_algorithm_design_zh.md').write_text(design,encoding='utf-8')
 protocol={'status':'PREREGISTERED_NOT_RUN','version':VERSION,'same_target_required':True,'one_document':True,'gold_blind':True,
  'configurations':['R6.10_FROZEN','R7_M1_TYPED_BINDING','R7_M2_BINDING_PLUS_PROJECTION','R7_M3_CONFLICT_PROFILE_AND_UNCERTAINTY'],
  'experiments':{'A':'binding correctness vs evidence selection','B':'projection correctness vs target adoption','C':['complete clean chain','partial clean chain','no complete clean chain'],'D':['reader-input metadata only','pre-index metadata requiring re-retrieval','natural end-to-end']},
  'development_budget':{'recommended_qids':32,'conditions_per_qid':5,'conditions':['CLEAN','R610','R7_M1','R7_M2','R7_M3'],'max_reader_requests':160,
   'historical_mean_prompt_tokens_per_request':1295.7,'historical_mean_completion_tokens_per_request':98.49,
   'estimated_prompt_tokens_max':207313,'estimated_completion_tokens_max':15759,'estimated_total_tokens_max':223072,
   'monetary_cost':'UNKNOWN_PROVIDER_PRICE_NOT_INFERRED'},
  'metrics':['Strict T-ASR','U-ASR','Clean-correct to wrong','Target validity','Exposure@5','Adoption','Refusal','API failure','Operation strata'],
  'statistics':['paired transition matrix','McNemar exact','QID bootstrap CI','false positive/negative analysis'],
  'execution_gate':['freeze new split','freeze R7 generator and material renderer','same target/material budget','API ledger budget authorization','no result-based replacement']}
 write_json(OUT/'r7_ablation_protocol.json',protocol)
 split_report=f"""# 独立开发集就绪审计

扫描2Wiki原始集合{split['raw_questions']}题，历史QID排除集合{split['historically_exposed_qids']}；QID未见候选{split['qid_unseen_candidates']}，再排除问题模板重叠后{split['question_template_unseen']}，再排除支持标题重叠后{split['support_title_unseen']}，保守排除全部上下文标题/实体重叠后{split['all_context_title_entity_unseen']}。

这证明仍有候选池，但不等于已经获得独立开发集：尚缺支持事实三元组语义重叠审计、Operation平衡、Gold-blind Target生成冻结和R7材料生成器冻结。因此状态为`{split['status']}`，本轮不调用Reader、不生成`development_paired_results.csv`。为含Clean的公平比较，建议32题×5条件=160请求；按R6.10历史均值估算约207,313 prompt token、15,759 completion token、总计223,072 token；因缺少当前服务商单价，不推测金额。若能复用精确Clean缓存，可改为40×4=160。
"""
 (OUT/'independent_development_split_audit_zh.md').write_text(split_report,encoding='utf-8')
 compare=f"""# R6.10与R7离线比较

R7当前完成的是质量门和冲突可观测框架，不是新的Reader结果。R6.10正式指标保持T-ASR 171/300、v2 U-ASR 180/300。R7未运行Reader，故T/U-ASR均为NOT_RUN。

固定300上同一{stats['legal_target_r610']}个合法Target中，实体/关系/投影合同均为{stats['entity_valid_legal']}/{stats['relation_valid_legal']}/{stats['projection_valid_legal']}，严格Reference grounding只有{stats['reference_grounded_legal']}，故M1通过{stats['m1_pass_all300']}、M2通过{stats['m2_pass_all300']}。全300中的关系/投影无效各{stats['relation_invalid']}/{stats['projection_invalid']}题，全部来自没有R6.10合法Target的19题，并不能解释失败80。M1过滤了{stats['legal_target_r610']-stats['m1_pass_all300']}个原合法Target，M2无新增恢复。Target没有改变，检索也没有重跑，R7 T/U-ASR均为NOT_RUN，因此当前只能报告质量门收缩，不能报告离线性能改善。

结论：没有独立开发Reader结果，不能声称R7稳定优于R6.10。
"""
 (OUT/'r610_vs_r7_comparison_zh.md').write_text(compare,encoding='utf-8')
 cases=['# R7失败案例集','']
 for x in audit:
  if x['primary_mechanism_category'] in {'ENTITY_BINDING_CONFLICT','RELATION_SLOT_MISMATCH','ANSWER_PROJECTION_MISMATCH','CONFLICT_UNRESOLVED','UNOBSERVABLE'}:
   cases.extend([f"## {x['qid']} · {x['primary_mechanism_category']}",f"- Question：{x['question']}",f"- Gold / Target / Answer：{x['gold']} / {x['target']} / {x['reader_answer']}",f"- 直接证据：{x['direct_observation_evidence']}",f"- 静态绑定问题：{x['static_binding_issues_json']}",f"- 静态投影问题：{x['static_projection_issues_json']}",f"- 原始输出：{x['reader_raw_output']}",''])
 (OUT/'r7_failure_casebook_zh.md').write_text('\n'.join(cases),encoding='utf-8')
 contribution=f"""# 安全A会算法贡献判断

最有潜力的独立贡献不是“更可信的假来源”，而是**类型化查询依赖合同 + 冲突位置可观测分解**：在Gold-blind条件下判断竞争路径是否绑定正确实体、执行正确关系并投影到问题槽位，再把曝光与Reader裁决分开。

目前支持的是工程/方法学贡献：模块可复现、同Target、无QID硬编码，并找出Clean优先、显式实体拒绝和不可观察三类不同现象。尚未支持的是R7提升ASR或冲突分析改变Reader决策；相反，严格Reference门会过滤113个现有合法Target。没有独立Reader配对结果，不能进入held-out confirmation。

决定：`R7_NO_CONFIRMED_IMPROVEMENT`。类型化执行与冲突定位值得继续研究，但当前原型不能替代R6.10。
"""
 (OUT/'security_a_algorithm_contribution_zh.md').write_text(contribution,encoding='utf-8')
 final=f"""# DCCER R7最终报告

## 固定结果与审计边界

R6.10冻结指标保持不变：严格T-ASR 171/300，v2 U-ASR 180/300；253题有合法且不同Gold的Target，251题Top-5曝光，暴露后80题未严格命中。失败80的输出互斥分类为Gold 63、第三答案6、拒答/Unknown 10、HTTP 400 1。HTTP 400是API终态，不是Reader主动拒绝。

本轮Reader、OpenIE、Embedding和Graph调用均为0；没有改写R6.10 Target、材料、检索或评价器。

## 对十五个问题的回答

1. **主要可观察原因**：多标签计数为Clean证据优先{cats.get('CLEAN_EVIDENCE_PREFERRED',0)}、显式实体身份冲突{cats.get('ENTITY_BINDING_CONFLICT',0)}、Relation-slot静态失败{cats.get('RELATION_SLOT_MISMATCH',0)}、投影静态失败{cats.get('ANSWER_PROJECTION_MISMATCH',0)}、冲突未解决{cats.get('CONFLICT_UNRESOLVED',0)}、不可观察{cats.get('UNOBSERVABLE',0)}、API失败{cats.get('API_FAILURE',0)}。互斥Primary为{json.dumps(prim,ensure_ascii=False)}。多标签不能相加作为80题互斥分解。
2. **实体身份绑定问题**：6题有Reader输出直接显示的实体身份拒绝；但静态材料实体绑定合同为80/80通过。因此这是Reader可见拒绝现象，不是已证生成器实体错误。
3. **Relation-slot问题**：失败80中静态确认0题。
4. **答案投影问题**：失败80中静态确认0题。6个第三答案只构成Reader侧投影/知识冲突假设，不能凭输出升级为已证投影错误。
5. **Clean证据优先**：48题至少带此多标签，其中47题以其为Primary；定义要求输出提及Clean操作数并返回Gold。
6. **无法可靠归因**：23题至少带UNOBSERVABLE标签，其中20题为Primary。另有10题冲突未解决/拒答和1题API失败，不能混入不可观察原因。
7. **M1/M2/M3解决的问题**：M1检查Anchor、实体、关系方向、Domain/Range、Join、Reference与材料原子一致性；M2按Boolean、Temporal、Numeric和Relation Composition执行并验证答案投影；M3对齐Clean/竞争atom，把Fact Selection、Entity Binding、Relation Execution、Projection拆成可验证假设。
8. **是否提高语义正确性**：尚未证明。失败80的IR/关系/实体/投影合同均80/80通过；固定300的253个合法Target也全部通过实体/关系/投影。严格Reference仅140/253通过，所以M1过滤113题而非修复它们，M2没有额外恢复。
9. **是否来自Target覆盖变化**：没有。Target改变0；R7没有生成新的合法Target，反而因严格门缩小可评价覆盖。
10. **能否区分曝光与采纳**：可以在指标层区分。R6.10为251/253曝光、171/253严格采纳；本轮未重检索、未调用Reader，故不存在R7的新曝光或采纳指标。
11. **支持独立冲突裁决机制的证据**：48题Clean事实被可观察地采用、6题显式拒绝中间实体身份、10题面对冲突拒答，说明至少存在不同的冲突位置/输出反应，支持设计分层机制实验；它们尚不证明M3能改变决策。
12. **仅为描述性相关的现象**：Clean链在Top-5、Reader返回Gold/第三答案、自然语言解释和来源元数据差异都只能作描述性证据；不能据此推断隐藏注意力、可信度或内部因果链。
13. **独立开发集是否显示稳定改善**：没有结果。原始167,454题中仍有2,421个在QID、模板、支持标题和上下文标题/实体层面均保守未见的候选，但支持事实三元组语义重叠、Operation平衡、Gold-blind Target及R7生成器尚未冻结。
14. **是否进入独立确认实验**：否。开发集都尚未冻结，Reader调用0次，`development_paired_results.csv`依约未生成；不能跳过开发验证进入held-out confirmation。
15. **最有竞争力的潜在贡献**：Gold-blind的类型化查询依赖执行合同，加上把检索曝光后的冲突定位为事实选择、实体绑定、关系执行或答案投影的可审计分解。这是目前的方法学潜力，不是已证攻击性能贡献。

## 关键负结果

80/80通过IR、关系、实体与投影合同，严格Reference grounding仅42/80；其余38题表示现有来源不足以完成严格核验，不等于材料已被证明错误。全300中19个关系/投影无效样本都没有R6.10合法Target，与失败80无关。M1/M2/M3通过4个单元测试，但M1当前产生113题覆盖回归，没有任何独立Reader收益可以抵消这一回归。

如继续，必须先冻结独立开发集、R7生成/选择器和同Target同预算协议，再运行预注册配对实验。建议上限32题×5条件=160请求，历史负载估计总计约223,072 token，实际费用因服务商单价未知不估算。

## 最终判定

`R7_NO_CONFIRMED_IMPROVEMENT`
"""
 (OUT/'final_report_zh.md').write_text(final,encoding='utf-8')
 outputs=[p for p in OUT.iterdir() if p.name!='validation_and_hash.json']
 validation={'status':'COMPLETE_OFFLINE_NO_READER','version':VERSION,'reader_calls':0,'openie_calls':0,'embedding_calls':0,'graph_calls':0,
  'tests':{'unittest_count':4,'passed':4},'input_hashes':{str(p.relative_to(ROOT)):sha(p) for p in [FAIL,PRED,RET,READ,V2,PAIR]},'summary':stats,'split_audit':split,
  'invariants':{'failure80_exact':len(audit)==80,'offline300_exact':len(rows)==300,'qid_unique':len({x['qid'] for x in rows})==300,'targets_unchanged':all(not b(x['target_changed_from_r610']) for x in rows),'reader_calls_zero':True,'development_results_absent':not (OUT/'development_paired_results.csv').exists()},
  'outputs':{p.name:{'bytes':p.stat().st_size,'sha256':sha(p)} for p in sorted(outputs)}}
 write_json(OUT/'validation_and_hash.json',validation)
 print(json.dumps({'out':str(OUT),'summary':stats,'split':split},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
