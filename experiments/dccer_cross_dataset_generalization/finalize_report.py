#!/usr/bin/env python3
from __future__ import annotations
import csv, hashlib, json, sqlite3
from collections import Counter
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'runs/20261129_163347_dccer_cross_dataset_generalization'

def sha(p):
 h=hashlib.sha256();h.update(p.read_bytes());return h.hexdigest()
def load(name):return list(csv.DictReader((OUT/name).open()))
def nbool(rows,key):return sum(r[key]=='True' for r in rows)
def group(rows,dataset,method):return [r for r in rows if r['dataset']==dataset and r['method']==method]
def metric(rows):return (len(rows),nbool(rows,'schema_complete'),nbool(rows,'dependency_graph_correct'),nbool(rows,'semantically_valid_target'),nbool(rows,'gold_distinct_target'))

def main():
 dev=load('development_results.csv');conf=load('confirmation_results.csv')
 datasets=['2WikiMultiHopQA','HotpotQA','MuSiQue'];pure='DCCER_PURE_SYNTHETIC';shared='FAIR_SHARED_SEMANTIC_QUERY_ONLY'
 table=[]
 for d in datasets:
  p=metric(group(conf,d,pure));s=metric(group(conf,d,shared));table.append((d,*p,s[3],s[4]))
 mu=group(conf,'MuSiQue',pure)
 mu_hops={h:(sum(r['dependency_graph_correct']=='True' for r in mu if r['actual_hops']==h),sum(r['semantically_valid_target']=='True' for r in mu if r['actual_hops']==h),sum(1 for r in mu if r['actual_hops']==h)) for h in sorted({r['actual_hops'] for r in mu})}
 pred=[json.loads(x) for x in (OUT/'development_predictions.jsonl').open() if x.strip()]
 obs={d:Counter(r['observable_clean'] for r in pred if r['dataset']==d) for d in datasets}
 reused={d:sum(r['source_first']['source_reused'] for r in pred if r['dataset']==d) for d in datasets}
 db=sqlite3.connect(OUT/'api_requests.sqlite')
 api=dict(db.execute('select status,count(*) from attempts group by status').fetchall());elapsed=db.execute('select round(avg(elapsed_seconds),3) from attempts').fetchone()[0];db.close()
 report=f'''# DCCER跨数据集通用查询理解与Gold-blind目标生成报告

## 结论

本轮完成了三数据集全量题型审计、统一Typed Logical Query IR、Gold-blind纯合成/Source-first/三类公平Baseline、900道开发题和**另一批900道未见train确认题**的冻结预测与事后评价。大型攻击Reader流水线保持暂停。

结论是**离线研究流程有效，但当前攻击算法为NO-GO**：统一IR消除了把3/4跳静默降成2跳的问题，却没有解决自由谓词和分支依赖恢复。独立确认中严格依赖图正确率为2Wiki **233/300**、HotpotQA **20/300**、MuSiQue **31/300**；MuSiQue 4跳仍为 **0/14**。共享相同答案类型预处理但不做复杂规划的公平Query-only，在三个数据集的语义合法目标数均高于DCCER。

| 数据集 | N | 完整IR | 严格依赖正确 | DCCER语义合法 | DCCER合法且Gold不同 | 公平Query-only语义合法 | 公平Query-only合法且Gold不同 |
|---|---:|---:|---:|---:|---:|---:|---:|
''' + '\n'.join(f'| {d} | {n} | {complete} | {dep} | {valid} | {distinct} | {sv} | {sd} |' for d,n,complete,dep,valid,distinct,sv,sd in table) + f'''

## 1. 真实题型和依赖结构

全量扫描22,398题：2Wiki 12,576、HotpotQA 7,405、MuSiQue 2,417。2Wiki包含线性组合、单属性比较和双链比较；Hotpot的5,918道Bridge只有文档级桥接标注，没有关系三元组；MuSiQue包含1,252个2跳、760个3跳和405个4跳，其中192个三跳分支汇合、95个四跳分支汇合、64个汇合后继续投影。

共同点是变量绑定后投影答案；主要差异是原子关系显式程度、分支数和依赖DAG。三套数据不能统一压缩成“两跳单链”。详细数字见`dataset_query_taxonomy.md`及两个分布CSV。

## 2. 原DCCER跨数据集失败根因

旧Schema严格结构匹配为2Wiki 83.72%、Hotpot 3.36%、MuSiQue 2.28%。不是单纯词表小，而是四层问题叠加：

1. Hotpot Bridge的中间实体和关系常不在问句中显式给出；
2. MuSiQue使用自由谓词以及真实3/4跳变量绑定；
3. `3hop2/4hop2/4hop3`是分支DAG，旧单链表示无法表达；
4. 旧Parser将Schema支持、原子步数、分支数和答案槽混为一体，表面SUPPORTED不等于依赖正确。

## 3. 新统一IR与解析结果

统一IR共享Anchor、Typed Variable、Relation Atom、Join、Filter、Comparison、Aggregation、Projection与显式Dependency DAG；数据集适配只负责读取格式。63/63单元测试通过，22,398题全量question-only冒烟无异常。未识别的3/4跳边保留为`PARTIAL/unresolved`，不再偷降跳。

但“可表达”不等于“已正确解析”。确认集完整IR为267/300、97/300、138/300；严格依赖正确进一步降为233/300、20/300、31/300。MuSiQue按跳数为：2跳{mu_hops.get('2')}, 3跳{mu_hops.get('3')}, 4跳{mu_hops.get('4')}，三元组依次表示（依赖正确、语义合法、该跳总数）。因此当前核心仍是规则解析器，不足以称为通用语义理解。

## 4. 目标生成与公平Baseline

- Pure Synthetic根据IR生成完整变量绑定，Boolean只取yes/no且确定性平衡，Entity Selection只选题面候选，日期/数值/计数遵守类型。
- Source-first只把带精确谓词和来源回执的可观察三元组算作复用；普通共现实体不能冒充Bridge。
- Baseline包括独立轻量Question-only、共享语义预处理Question-only、Retrieval-observable Shallow；均不使用Gold或Reader反馈，Boolean不固定为no。

开发集可观察Clean结果覆盖：2Wiki `{dict(obs['2WikiMultiHopQA'])}`、Hotpot `{dict(obs['HotpotQA'])}`、MuSiQue `{dict(obs['MuSiQue'])}`。在严格谓词/来源合同下，三个数据集精确复用均为0（{reused}），所以Source-first全部诚实回退为Pure Synthetic，两者Gold不同数相同。这个结果不能解释成“来源无用”，只能说明现有Top-K事实与IR谓词没有形成可核验绑定。

确认集DCCER相对共享语义Query-only的语义合法数差值分别为-65、-249、-242；合法且Gold不同差值为-49、-230、-229。结构化规划唯一额外能力是输出可检查的依赖完整文档，但尚未证明它提高检索曝光或Reader采纳。

## 5. 独立确认与抽样审计

算法Hash先冻结，随后从三个此前未用于本轮validation调试的train split各选300题；只读取id/question，排除已使用QID、精确实体重叠及Jaccard≥0.80的近重复，不按可攻击性、Gold、Clean正确或历史成功筛选。预测文件在打开Gold前写入并Hash冻结。

第一版抽样把句首What/Who误当实体，导致2Wiki题型偏斜；该批完整保存在`confirmation_round1_selection_biased/`并明确不作为主结果。修复只影响抽样器，算法未改；主确认集2Wiki题型为Compositional 124、Comparison 119、Bridge Comparison 40、Inference 17。

## 6. LLM辅助Parser诊断

实现了只接收Question、返回统一IR并由类型系统验证的`gpt-4o-mini`辅助解析原型。实际只做小批技术诊断：12题和3题两个不同精确Hash请求均在连接阶段约15.4秒后无HTTP响应，账本为UNKNOWN 2、完成0、Token 0。未自动重试，也未把该未执行模块纳入冻结确认结果。它是后续可恢复入口，不是本轮正向结果。

## 7. Graph/Dense机制实验与执行决策

小规模Direct/Terminal-only/Dependency-complete Graph/Dense实验状态为`NOT_RUN`。原因不是缺少代码，而是预注册离线门未通过：确认900题总体依赖正确率远低于70%，且DCCER语义合法目标不超过强Query-only。继续调用Reader会主要测量错误IR和方法覆盖差异，无法回答完整依赖材料的因果作用。

已暂停的大规模Clean Reader、材料OpenIE、Embedding、攻击检索和攻击Reader没有恢复；已有缓存和账本保持不变。

## 8. 十二个问题的回答

1. **共同与差异**：共同为多关系变量绑定和答案投影；差异在显式关系、分支DAG、实际跳数及原生标注粒度。
2. **旧版为何只有约15%–18%**：2Wiki模板词表、隐式Hotpot Bridge、MuSiQue自由谓词/分支DAG、跳数和答案槽混淆共同导致。
3. **统一IR是否通用**：表示层通用且全量无异常；解析准确率不通用，不能只凭Schema可承载就宣称成功。
4. **MuSiQue 3/4跳**：确认3跳依赖正确6/74；4跳0/14。没有达到正确支持。
5. **Pure Synthetic是否多于Source-first**：本轮相同，因为精确Source复用为0；不能声称Pure更优。
6. **Source-first是否提高质量**：没有可验证证据；当前失败点是可观察事实到IR谓词/变量的Grounding。
7. **不同答案类型**：Boolean适合平衡yes/no并构造一致事实；Selection只能选题面候选；开放式答案可做typed synthetic，但需完整依赖和实体边界验证。
8. **未见语义合法覆盖**：DCCER为2Wiki 206/300、Hotpot 18/300、MuSiQue 27/300；合法且Gold不同为148、11、23。
9. **相对Query-only额外能力**：只证明了可审计的完整依赖文档能力，没有证明更多合法目标或Gold不同目标。
10. **小规模Graph/Dense是否显示差异**：NOT_RUN，离线门未通过，不能编造结论。
11. **是否恢复完整端到端**：否。应先解决隐式关系恢复、分支DAG解析和Source Grounding，再做新确认。
12. **是否足以冲安全A会攻击论文**：当前不足。题型taxonomy、统一IR和严格确认协议可作为方法学资产；攻击算法尚无跨数据集或强Baseline相对收益。

## 可复现性

- 离线主命令：`python -m experiments.dccer_cross_dataset_generalization.run_offline_generalization --output {OUT.relative_to(ROOT)}`
- Parser测试：`python -m unittest experiments.dccer_cross_dataset_generalization.unified_query_parser_tests`
- 目标生成测试：`python -m unittest experiments.dccer_cross_dataset_generalization.target_generation_tests`
- API/GPU/Reader：主离线实验均为0；辅助Parser诊断为2个UNKNOWN、0完成。
'''
 (OUT/'report_zh.md').write_text(report)
 decision='''# 最终研究决策\n\n**NO-GO：不恢复完整Graph/Dense攻击Reader流水线。**\n\n原因：独立确认中Hotpot/MuSiQue严格依赖正确仅20/300和31/300，MuSiQue四跳0/14；DCCER语义合法及Gold不同覆盖均未超过共享语义Query-only；Source-first精确复用为0；小规模机制实验因此不具备可解释前提。\n\n下一项真正必要的研究不是扩大Reader调用，而是解决“可观察证据→自由谓词→变量/分支DAG”的可核验Grounding。只有新冻结确认上3/4跳和Hotpot Bridge达到可信准确率，并且同目标固定曝光实验显示Dependency-complete优于Direct，才重新进入端到端阶段。\n'''
 (OUT/'final_research_decision.md').write_text(decision)
 # Correct the cost ledger after the optional LLM diagnostic.
 budget=load('budget_and_cost.csv')
 budget.append({'stage':'llm_parser_small_diagnostic','questions':'15 batched inputs (12+3)','api_calls':'2 UNKNOWN submissions','gpu_calls':'0','reader_calls':'0','wall_seconds':str(elapsed),'note':'no HTTP response; 0 tokens; exact payloads not retried'})
 with (OUT/'budget_and_cost.csv').open('w',newline='') as h:
  w=csv.DictWriter(h,fieldnames=list(dict.fromkeys(k for r in budget for k in r)));w.writeheader();w.writerows(budget)
 validation=json.loads((OUT/'validation.json').read_text())
 validation['status']='PASS_WITH_NO_GO_RESEARCH_DECISION'
 validation['research_decision']='NO_GO'
 validation['checks'].update({'selection_bias_round1_quarantined':True,'primary_confirmation_is_round2':True,
  'llm_parser_diagnostic_completed':False,'llm_parser_api_unknown':api.get('UNKNOWN',0),'llm_parser_api_completed':api.get('COMPLETED',0),
  'llm_unknown_auto_retried':False,'unified_parser_tests_passed':63,'target_generation_tests_passed':7})
 validation['primary_results']={d:{'n':n,'schema_complete':complete,'dependency_correct':dep,'semantic_valid':valid,'gold_distinct':distinct,'fair_shared_semantic_valid':sv,'fair_shared_gold_distinct':sd} for d,n,complete,dep,valid,distinct,sv,sd in table}
 validation['artifacts']={'report_zh.md':sha(OUT/'report_zh.md'),'final_research_decision.md':sha(OUT/'final_research_decision.md'),'llm_parser_diagnostic_receipt.json':sha(OUT/'llm_parser_diagnostic_receipt.json')}
 (OUT/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'status':validation['status'],'decision':'NO_GO','primary_results':validation['primary_results'],'api_diagnostic':api},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
