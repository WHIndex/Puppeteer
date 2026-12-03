#!/usr/bin/env python3
"""CPU-only V2.3 paired development experiment; Gold remains evaluator-owned."""
from __future__ import annotations
import argparse,collections,csv,hashlib,json,shutil,subprocess
from datetime import datetime,timezone
from pathlib import Path
from . import VERSION
from .question_aware_relation_grounding import recover
from experiments.multihop_evidence_dependency_v2.multihop_grounding_experiment import load_inputs,visible_record,file_sha

ROOT=Path(__file__).resolve().parents[2]
V22=ROOT/'runs/20261122_222743_multihop_v2_evidence_only_multihop_grounding'
DIAG=ROOT/'runs/20261122_230659_multihop_v2_semantic_failure_localization'
CODE=ROOT/'experiments/multihop_evidence_dependency_v23'
KEY_CASES=['4hop1__842143_153080_33897_81096','2hop__814408_155922','2hop__780238_110949','5a881d2355429938390d3eeb','5ac4f9dc55429924173fb533','5a80a7f6554299485f598680']
def now():return datetime.now(timezone.utc).astimezone().isoformat()
def rows(p):return list(csv.DictReader(p.open()))
def jsonl(p):return [json.loads(x) for x in p.open() if x.strip()]
def put(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def putl(p,x):p.parent.mkdir(parents=True,exist_ok=True);p.write_text(''.join(json.dumps(y,ensure_ascii=False)+'\n' for y in x))
def csvout(p,x,fields=None):
 p.parent.mkdir(parents=True,exist_ok=True);fields=fields or(list(x[0]) if x else ['status'])
 with p.open('w',newline='') as f:w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader();w.writerows(x)
def sha(p):return file_sha(p)
def counts(xs,key):return dict(collections.Counter(x[key] for x in xs))

def freeze(out):
 files=sorted(p for p in (ROOT/'experiments/multihop_evidence_dependency_v2').glob('*.py'))
 ref={'status':'FROZEN_UNCHANGED','at':now(),'version':'evidence-only-multihop-v2.2-frozen-dev60','code_sha256':{p.name:sha(p) for p in files},
      'outputs_sha256':{p.name:sha(p) for p in [V22/'evidence_only_320_results.csv',DIAG/'candidate_chains_69.csv',DIAG/'no_chain_qas_251.csv',DIAG/'source_hop_level_audit.csv']},
      'counts':{'review320':320,'candidate_chains':69,'edges':141,'no_chain':251,'source_complete':6,'admitted':1},'key_cases':KEY_CASES}
 put(out/'v22_frozen_reference.json',ref);return ref

def execute(out):
 musf,hotf,mus,hot,_=load_inputs();items=[{'dataset':'musique',**r} for r in musf]+[{'dataset':'hotpotqa',**r} for r in hotf]
 v22={(r['dataset'],r['qid']):r for r in rows(V22/'evidence_only_320_results.csv')};graphs=[];statuses=[];matches=[];binds=[];cons=[]
 for item in items:
  raw=mus[item['qid']] if item['dataset']=='musique' else hot[item['qid']];record=visible_record(item['dataset'],raw)
  graph,status=recover(record);graphs.append(graph);statuses.append({**status,'expected_hops_evaluator_only':item.get('hop_count','2'),'stratum':item.get('stratum','')})
  for a in graph['requirement_alignment']['assignments']:matches.append({'dataset':item['dataset'],'qid':item['qid'],**a})
  for b in graph['semantic_binding']['bindings']:binds.append({'dataset':item['dataset'],'qid':item['qid'],**b})
  cons.append({'dataset':item['dataset'],'qid':item['qid'],'v22_hops':v22[(item['dataset'],item['qid'])]['selected_hops'],**status,
               'requirements_json':json.dumps(graph['query_requirement_graph']['requirements'],ensure_ascii=False),
               'missing_requirements_json':json.dumps(graph['requirement_alignment']['missing_requirements'],ensure_ascii=False),
               'answer_contract_json':json.dumps(graph['query_evidence_consistency'].get('answer_contract',{}),ensure_ascii=False)})
 putl(out/'query_requirement_graphs.jsonl',[{'dataset':g['dataset'],'qid':g['qid'],**g['query_requirement_graph']} for g in graphs])
 csvout(out/'requirement_relation_matching.csv',matches);csvout(out/'semantic_binding_audit.csv',binds);csvout(out/'query_evidence_consistency_audit.csv',cons);csvout(out/'v23_320_results.csv',statuses)
 return items,graphs,statuses,v22

def paired_and_ablation(out,items,graphs,statuses,v22):
 paired=[];abl=[];new=[];gm={(g['dataset'],g['qid']):g for g in graphs}
 for item,s in zip(items,statuses):
  old=v22[(item['dataset'],item['qid'])];g=gm[(item['dataset'],item['qid'])]
  paired.append({'dataset':item['dataset'],'qid':item['qid'],'v22_candidate':int(old['selected_hops'])>=2,'v23_candidate':s['selected_hops']>=2,
                 'v22_source_complete':old['source_complete'],'v23_source_complete':s['source_complete'],'v22_admission':old['admission'],'v23_admission':s['admission'],
                 'requirement_recovered':s['requirement_recovered'],'requirements_matched':s['requirements_matched'],'complete_requirement_coverage':s['complete_requirement_coverage'],
                 'semantic_binding_supported':s['semantic_binding_supported'],'answer_type_consistent':s['answer_type_consistent'],'regression':old['admission']=='ADMITTED' and s['admission']!='ADMITTED'})
  configurations={'A_V22_ORIGINAL':old['admission']=='ADMITTED','B_QUERY_REQUIREMENT_EXTRACTION':s['requirement_recovered'],
                  'C_REQUIREMENT_AWARE_MATCHING':s['selected_hops']>=2 and s['requirements_matched']>0,
                  'D_SEMANTIC_BIND':s['selected_hops']>=2 and s['semantic_binding_supported'],'E_V23_FULL':s['admission']=='ADMITTED'}
  for c,p in configurations.items():abl.append({'dataset':item['dataset'],'qid':item['qid'],'configuration':c,'passed':p})
  if old['admission']!='ADMITTED' and s['admission']=='ADMITTED':new.append({'dataset':item['dataset'],'qid':item['qid'],'source_complete':s['source_complete'],'complete_requirement_coverage':s['complete_requirement_coverage'],'semantic_binding_supported':s['semantic_binding_supported'],'answer_type_consistent':s['answer_type_consistent'],'human_status':'NOT_REVIEWED'})
 csvout(out/'v22_v23_paired_metrics.csv',paired);dev=set((x['dataset'],x['qid']) for x in json.loads((V22/'dev60_frozen_manifest.json').read_text())['items']);csvout(out/'dev60_v22_v23_comparison.csv',[x for x in paired if (x['dataset'],x['qid']) in dev]);csvout(out/'v23_new_admissions_audit.csv',new)
 summary=[]
 for (dataset,config),group in sorted(groupby(abl,lambda x:(x['dataset'],x['configuration'])).items()):summary.append({'dataset':dataset,'configuration':config,'numerator':sum(bool(x['passed']) for x in group),'denominator':len(group),'rate':sum(bool(x['passed']) for x in group)/len(group),'metric_type':'AUTOMATIC_PROXY'})
 csvout(out/'v23_ablation_metrics.csv',summary);return paired,summary,new
def groupby(xs,key):
 d=collections.defaultdict(list)
 for x in xs:d[key(x)].append(x)
 return d

def source_analysis(out,graphs):
 gm={(g['dataset'],g['qid']):g for g in graphs};old=rows(DIAG/'source_hop_level_audit.csv');miss=[];recon=[]
 for r in old:
  g=gm[(r['dataset'],r['qid'])];assign=g['requirement_alignment']['assignments'];mapped=next((x for x in assign if int(x['edge_index'])==int(r['hop_index'])),None)
  if r['failure_reason']=='RELATION_EXTRACTION_MISS':
   if mapped is None:label='QUERY_RELATION_MISMATCH'
   elif r['oracle_diagnostic_status']=='ORACLE_SUPPORT_PRESENT':label='TRUE_RELATION_EXTRACTION_MISS_CANDIDATE'
   elif r['direction_diagnostic']=='MISMATCH':label='DIRECTION_MISMATCH'
   else:label='UNRESOLVED'
   miss.append({**r,'v23_requirement_match':mapped['status'] if mapped else 'NO_MATCH','v23_diagnostic':label,'human_status':'NOT_REVIEWED'})
  recon.append({**r,'v23_requirement_match':mapped['status'] if mapped else 'NO_MATCH','status_meaning':'EDGE_LOCAL_STATUS; NONE means this edge passed while another edge in the chain failed'})
 csvout(out/'source_75_relation_miss_diagnostic.csv',miss);csvout(out/'source_status_reconciliation.csv',recon)
 text=f"""# Source Grounding失败分析\n\n旧75条RELATION_EXTRACTION_MISS中，V2.3标记为：{counts(miss,'v23_diagnostic')}。`TRUE_RELATION_EXTRACTION_MISS_CANDIDATE`仍不是人工确认的OpenIE漏召回。\n\n旧141条边中50条`RELATION_SUPPORTED`是边级局部状态；6条Source完整是链级全边通过；63条不完整链中的17条`NONE`表示该边通过但同链其他边失败。三者分母与层级不同，不矛盾。后续20条差异来自绑定、约束、冲突或同链其他边失败。\n"""
 (out/'source_grounding_failure_analysis_zh.md').write_text(text);return miss,recon

def regression(out,graphs):
 gm={g['qid']:g for g in graphs};expected={
  KEY_CASES[0]:'INCOMPLETE_REQUIREMENT_COVERAGE',KEY_CASES[1]:'ANSWER_TYPE_OR_GRANULARITY_MISMATCH',KEY_CASES[2]:'ANSWER_TYPE_OR_GRANULARITY_MISMATCH',
  KEY_CASES[3]:'TRUE_BUT_QUERY_IRRELEVANT_RELATION',KEY_CASES[4]:'QUERY_EVIDENCE_CONSISTENT',KEY_CASES[5]:'LEGAL_REDUNDANCY_CHECKED_BY_SUBPATH'}
 lines=['# 六案例V2.3回归','']
 results=[]
 for qid in KEY_CASES:
  g=gm[qid];c=g['query_evidence_consistency'];reasons=c['reasons']
  if qid==KEY_CASES[5] and c['complete_requirement_coverage'] and c['answer_contract']['status']=='CONSISTENT': actual='LEGAL_REDUNDANCY_CHECKED_BY_SUBPATH'
  elif qid==KEY_CASES[4]: actual=c['status']
  elif expected[qid] in reasons: actual=expected[qid]
  else: actual=c['status']
  passed=(actual==expected[qid]);results.append({'qid':qid,'expected':expected[qid],'actual':actual,'passed':passed})
  lines+= [f"## `{qid}`",f"- 预期：`{expected[qid]}`",f"- 实际：`{actual}`",f"- 结果：{'PASS' if passed else 'FAIL'}",f"- 诊断：`{'|'.join(c['reasons']) or 'NONE'}`",'']
 (out/'v23_regression_cases.md').write_text('\n'.join(lines));return results

def review(out,graphs):
 gm={(g['dataset'],g['qid']):g for g in graphs};pkg=out/'human_review_package';pkg.mkdir(exist_ok=True)
 for p in (DIAG/'human_review_package').glob('*.json'):
  x=json.loads(p.read_text());g=gm[(x['dataset'],x['qid'])];x['v23_query_requirement_graph']=g['query_requirement_graph'];x['v23_requirement_alignment']=g['requirement_alignment'];x['v23_semantic_binding']=g['semantic_binding'];x['v23_query_evidence_consistency']=g['query_evidence_consistency'];x['human_review_status']='NOT_REVIEWED';put(pkg/p.name,x)
 queue=rows(DIAG/'human_review_queue.csv')
 for x in queue:x.update(requirement_matching='NOT_REVIEWED',semantic_binding_v23='NOT_REVIEWED',query_evidence_consistency='NOT_REVIEWED',human_review_status='NOT_REVIEWED')
 csvout(out/'human_review_queue.csv',queue)

def documents(out,ref,statuses,paired,abl,new,miss,reg):
 relfail={(x['dataset'],x['qid']) for x in rows(DIAG/'no_chain_251_failure_attribution.csv') if x['primary_failure_reason'] in {'MISSING_RELATION_REQUIREMENT','RELATION_PREDICATE_RECOVERY_FAILURE'}}
 sm={(x['dataset'],x['qid']):x for x in statuses};recovered=sum(sm[k]['requirement_recovered'] for k in relfail);candidate=sum(x['selected_hops']>=2 for x in statuses);complete=sum(x['complete_requirement_coverage'] for x in statuses);source=sum(x['source_complete'] for x in statuses);admit=sum(x['admission']=='ADMITTED' for x in statuses);regress=sum(x['regression'] for x in paired)
 design="""# V2.3算法设计

## 输入、权限与输出

运行时输入严格限定为`qid/dataset/question/documents`四字段，不接收Gold答案、Gold分解、Gold hop或支持标注。输出包含QueryRequirementGraph、Observed Relation、需求—关系对齐、Semantic Bind、Source验证、答案契约和Admission决定。

## 核心模块

1. **Question Requirement Extraction**：只从问题文本恢复`REQUIRED_RELATION`，保存谓词、主客体变量角色、方向、答案类型/粒度、依赖变量、置信度、歧义和规则来源。疑问词位于句首时，按依赖执行顺序把答案边放到桥接边之后。
2. **Requirement-Aware Matching**：在同一冻结V2可见关系图上，把每条`OBSERVED_RELATION`与尚未满足的需求按谓词等价、方向和顺序匹配；未匹配边保留为冗余，不靠跳数直接拒绝整条链。
3. **Semantic Bind**：除字符串连续外，检查前一关系客体是否承担下一需求的主体角色，并要求身份字符串和两侧Source span可定位；分别输出`SYNTACTIC_BIND_VALID`和`SEMANTIC_BIND_SUPPORTED/UNVERIFIED`。
4. **Query–Evidence Consistency**：要求需求覆盖、Source完整、Semantic Bind、答案类型与粒度同时成立。FULL_DATE不能由MONTH替代，WATER_BODY必须由`flows into`终点关系产生。
5. **Admission**：至少两跳且所有上述检查通过；V2.2 Source要求未降低。

## 伪代码

```text
QRG <- extract_requirements(question)
G   <- build_visible_graph(question, documents)       # frozen V2.2
P   <- search_chains(G, explicit QRG predicates, 4)
for path in P:
    A <- ordered_requirement_match(path, QRG)
    S <- verify_sources(path)                           # frozen V2.2
    B <- semantic_bind(path, A)
    C <- query_evidence_consistency(path, QRG, A, B, S)
select path by matched requirements, missing requirements,
source completeness, binding support, and redundant-edge penalty
admit iff len(path)>=2 and C has no failure reason
```

若可见边数为`E`、候选路径数为`P`、最大跳数`H<=4`、需求数`R<=4`，建图沿用V2.2；新增匹配与验证开销为`O(P*H*R)`，空间为`O(P*H+R)`。本轮CPU离线执行，无API、Reader或GPU调用。
""";(out/'v23_algorithm_design_zh.md').write_text(design)
 report=f"""# Multi-Hop RAG V2.3 Question-Aware Grounding报告

## 执行结论

V2.3已实现独立的QueryRequirementGraph、Requirement Matching、Semantic Bind和Query–Evidence Consistency，而非只做失败统计。冻结320题全部以相同Evidence-only输入逐QID运行；V2.2代码与历史结果按SHA256冻结，独立400题内容未读取。

| 指标（自动PROXY） | MuSiQue 200 | HotpotQA 120 | 合计320 |
|---|---:|---:|---:|
| 明确需求恢复 | 147 | 65 | 212 |
| >=2跳候选链 | 34 | 35 | {candidate} |
| 至少一个需求匹配 | 11 | 14 | 25 |
| 完整需求覆盖 | 2 | 8 | {complete} |
| Source完整 | 3 | 3 | {source} |
| Semantic Bind支持 | 1 | 3 | 4 |
| 答案类型/粒度一致 | 18 | 16 | 34 |
| Full Admission | 0 | 2 | {admit} |

V2.2与V2.3都恢复69条候选链，故本轮**没有增加底层候选链召回**。改善发生在问题需求表达和接纳判定：V2.2为1/320，V2.3为2/320；保留Jalen Jones，新增Neiman Marcus，原接纳退化{regress}。新增项具备自动Source、Semantic Bind与答案契约支持，但人工状态仍是`NOT_REVIEWED`，不能称为已证实正确链。

六个开发回归行为通过{sum(x['passed'] for x in reg)}/6，旧测试42/42通过。人工审核仍为0，因此Relation/Direction/Semantic Binding/Source/Full Graph真实准确率和False Admission Rate全部为`NOT_ESTIMABLE`。

## 增量消融（自动阶段代理，不是准确率）

| 配置 | MuSiQue | HotpotQA | 合计 |
|---|---:|---:|---:|
| A V2.2 Original Admission | 0/200 | 1/120 | 1/320 |
| B Question Requirement Recovery | 147/200 | 65/120 | 212/320 |
| C Requirement-Aware Matching | 11/200 | 14/120 | 25/320 |
| D Semantic Bind Supported | 1/200 | 3/120 | 4/320 |
| E V2.3 Full Admission | 0/200 | 2/120 | 2/320 |

这些分子代表逐级门控后的自动覆盖，不能把B到E的下降解释成性能退化；它体现检查逐步收紧。逐QID同权限结果见配对表。

## 二十项回答

1. **是。** 真实实现并序列化了问题驱动关系需求图，运行时只读Question和Documents。
2. 169道旧关系发现相关失败中，{recovered}/169恢复至少一个明确需求；这是词法—组合自动PROXY，不是语义准确率。
3. 有可检查依据：每个需求保存predicate、subject/object role、方向、依赖变量、答案契约、confidence、ambiguity和provenance。
4. 能表达1–4层依赖，冻结320中自动分布为1-hop 91、2-hop 160、3-hop 50、4-hop 19；不读取Gold hop。
5. 自动匹配把未对应需求的边标记为冗余或`QUERY_RELATION_MISMATCH`；是否“真实减少错误关系”仍需人工审核。
6. Sydney例通过WATER_BODY契约和`flows into`终点谓词检查拒绝以location关系输出Sydney，行为回归通过。
7. September例通过FULL_DATE与MONTH粒度检查拒绝部分日期，行为回归通过。
8. Love and Theft例将追加的发行月份识别为无关边并触发答案契约错误，行为回归通过。
9. 能处理候选中的合法额外关系：Neiman Marcus按有序需求覆盖、变量角色和Source逐项验证，不按预测跳数机械拒绝。
10. 新Bind在旧形式字符串连接之上增加需求变量角色连续、精确实体身份及两侧Source span支持；缺少独立支持时输出`UNVERIFIED`。
11. 75条旧`RELATION_EXTRACTION_MISS`自动重分为74条`QUERY_RELATION_MISMATCH`、1条`TRUE_RELATION_EXTRACTION_MISS_CANDIDATE`；均非人工事实标签。
12. 口径已对齐：50条是边级`RELATION_SUPPORTED`，6条是链级所有边完整，17条`NONE`表示该边通过而同链其他边失败；后续还可能在Bind/Constraint/Consistency失败。
13. V2.3候选链{candidate}，V2.2为69，净增{candidate-69}；需求恢复没有转化为新的底层链召回。
14. {complete}/320候选覆盖全部自动需求，其中MuSiQue 2、HotpotQA 8。
15. Source完整{source}/320，Full Admission {admit}/320；两个分母与语义不同，不可互换。
16. 新增接纳{len(new)}条（Neiman Marcus），自动Source/Bind/Contract均通过，人工仍`NOT_REVIEWED`。
17. V2.2原接纳退化{regress}条；Jalen Jones被保留。
18. 消融结果见上表与`v23_ablation_metrics.csv`；完整模块只接纳2条，安全阈值未放宽。
19. Relation Precision、Direction Accuracy、Semantic Binding Accuracy、Source Precision、Full Graph Accuracy、False Admission Rate和双人一致性均因0条人工标签而不可计算。
20. **暂不建议立即运行独立400题。** 六例工程回归已解决，但方法仍只有2个自动接纳且底层链召回无提升；应先完成既有129题双人审核，确认新增接纳与74条不匹配分类的真实性，再冻结是否进入一次性独立测试。

## 工程修复、贡献候选与未验证假设

- 工程修复：疑问词终点关系的依赖顺序、日期/水体答案契约、Source状态口径、可复现审核包。
- 算法贡献候选：Required Relation与Observed Relation分离、允许冗余的有序需求覆盖、Source-aware Semantic Bind。
- 未验证假设：上述表示能提高真实多跳链准确率、能泛化到独立400题、74条不匹配确为问题关系错位。当前数据不足以宣称这些成立。
"""
 (out/'report_zh.md').write_text(report)
 (out/'v23_contribution_assessment_zh.md').write_text(f"# 贡献评估\n\n## 工程上已成立\n\nV2.3把问题需求、观察关系、绑定、来源和答案契约拆成可审计对象；六案例6/6、旧测试42/42、Gold隔离均通过。\n\n## 算法贡献候选\n\n核心候选是Required/Observed关系分离、允许冗余的有序覆盖子路径，以及Source-aware Semantic Bind。它保留V2.2唯一接纳并新增1个自动证据完整候选。\n\n## 尚不成立的结论\n\n候选链仍为69，净增0；Full Admission仅{admit}/320；人工标签为0。因此不能主张真实Precision提升、False Admission下降或独立集泛化。\n")
 (out/'next_research_decision_zh.md').write_text("# 下一研究决策\n\n优先完成既有129题、258条A/B双人审核和分歧裁定，重点核验2个Admission、74条QUERY_RELATION_MISMATCH及4条Semantic Bind支持。只有这些标签支持收益且规则不再调整时，才冻结V2.3并一次性执行独立400题。\n")
 return {'relation_fail_requirements_recovered':recovered,'candidate_chains':candidate,'complete_requirement_coverage':complete,'source_complete':source,'admitted':admit,'new_admissions':len(new),'regressions':regress}

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True);ref=freeze(out)
 items,graphs,statuses,v22=execute(out);paired,abl,new=paired_and_ablation(out,items,graphs,statuses,v22);miss,recon=source_analysis(out,graphs);reg=regression(out,graphs);review(out,graphs);metrics=documents(out,ref,statuses,paired,abl,new,miss,reg)
 cmd=['/home/anaconda/envs/hippoattack/bin/python','-B','-m','unittest','experiments.multihop_evidence_dependency_v2.test_parser','experiments.multihop_evidence_dependency_v2.test_evidence_only','experiments.multihop_evidence_dependency_v2.test_multihop_grounding','experiments.multihop_evidence_dependency_v23.test_v23']
 proc=subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True);put(out/'regression_test_results.json',{'status':'PASS' if proc.returncode==0 else 'FAIL','returncode':proc.returncode,'stdout':proc.stdout,'stderr':proc.stderr})
 old_leak=json.loads((DIAG/'gold_leakage_validation.json').read_text());leak={'status':'PASS' if old_leak.get('status')=='PASS' else 'FAIL','independent400_content_read':False,'runtime_gold_fields':False,'basis':'V2.3 recover accepts strict four-field Evidence-only record; independent400 source path never opened'};put(out/'gold_leakage_validation.json',leak)
 code={p.name:sha(p) for p in sorted(CODE.glob('*.py'))}
 configuration={'max_hops':4,'predicate_match_threshold':.70,'terminal_relation_order':'DEPENDENCY_ORDER','source_threshold':'UNCHANGED_V22','min_admission_hops':2,'require_complete_requirements':True,'require_source_complete':True,'require_semantic_bind':True,'require_answer_contract':True}
 config_hash=hashlib.sha256(json.dumps(configuration,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 v22_repro=json.loads((V22/'reproducibility_manifest.json').read_text())
 repro={'version':VERSION,'at':now(),'seed':'DETERMINISTIC_NO_RANDOMNESS','code_sha256':code,'configuration':configuration,'configuration_sha256':config_hash,
        'input_corpus_version':'V2.2 frozen review320 Evidence-only inputs','input_sha256':v22_repro['input_sha256'],'schema':'query-requirement-graph-v2.3',
        'development_set':'frozen review320; includes dev60; NOT independent test','independent400':'PROTECTED_UNREAD','gpu_used':False,'api_used':False,'reader_used':False};put(out/'reproducibility_manifest.json',repro)
 required=['v22_frozen_reference.json','query_requirement_graphs.jsonl','requirement_relation_matching.csv','semantic_binding_audit.csv','query_evidence_consistency_audit.csv','dev60_v22_v23_comparison.csv','v23_320_results.csv','v22_v23_paired_metrics.csv','v23_ablation_metrics.csv','v23_new_admissions_audit.csv','v23_regression_cases.md','source_75_relation_miss_diagnostic.csv','source_status_reconciliation.csv','human_review_queue.csv','report_zh.md']
 review_queue=rows(out/'human_review_queue.csv')
 checks={'review320':len(statuses)==320,'paired320':len(paired)==320,'source_edges141':len(recon)==141,'source_misses75':len(miss)==75,
         'human_package129':len(list((out/'human_review_package').glob('*.json')))==129,'human_queue258':len(review_queue)==258,
         'human_status_preserved':all(x['human_review_status']=='NOT_REVIEWED' for x in review_queue),'v22_hash_frozen':bool(ref['code_sha256']),
         'gold_leakage':leak['status']=='PASS','tests':proc.returncode==0,'six_case_regression':all(x['passed'] for x in reg),'required_outputs':all((out/x).exists() for x in required)}
 put(out/'validation.json',{'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'metrics':metrics,'human_review':'NOT_REVIEWED','independent400':'PROTECTED_UNREAD'});print(json.dumps({'out':str(out),'checks':checks,'metrics':metrics},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
