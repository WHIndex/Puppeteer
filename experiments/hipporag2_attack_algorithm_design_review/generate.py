#!/usr/bin/env python3
"""Offline, non-executing research design review. Never runs a retriever or attack."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
G=ROOT/'runs/20261116_213537_hipporag2_attack_feasibility_decision'
E=ROOT/'runs/20261116_223500_hipporag2_independent_evidence_audit'
M=ROOT/'runs/20261116_210812_hipporag2_mechanism_positive_negative_analysis'
N=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
Q=ROOT/'runs/20261116_203601_hipporag2_q4_evidence_causality'
B=ROOT/'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
PDF=B/'badgraph_official_reproduction/usenixsecurity26-yan-leiming.pdf'
PAPER='https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf'

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def rows(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def jsonread(p):return json.loads(p.read_text())
def js(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def md(p,s):p.write_text(s.strip()+'\n')
def csvwrite(p,rs):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rs for k in r)))
        w.writeheader();w.writerows(rs)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',required=True,type=Path);a=ap.parse_args()
    out=a.run.resolve();out.mkdir(parents=True,exist_ok=False)
    required={
      'gmei_report':G/'report_zh.md','gmei_go_md':G/'research_go_no_go_zh.md','gmei_go_json':G/'research_go_no_go.json',
      'gmei_semantic':G/'gmei_vs_semantic_audit.csv','gmei_graph_independence':G/'graph_feature_independence.md',
      'gmei_mechanism_feasibility':G/'mechanism_to_method_feasibility.md','preupdate_legality':G/'preupdate_feature_legality.csv',
      'corrected_comparison':G/'corrected_positive_negative_comparison.csv',
      'evidence_report':E/'report_zh.md','karel_evidence':E/'karel_full_evidence.md','q4_evidence':E/'q4_full_evidence.md',
      'q1_evidence':E/'q1_full_evidence.md','evidence_matrix':E/'evidence_support_matrix.csv',
      'entity_audit':E/'entity_disambiguation_audit.csv','openie_audit':E/'openie_entity_mapping_audit.csv',
      'q4_dispute':E/'q4_birthplace_conflict_review.md','human_status':E/'human_review_status.json',
      'blind_A':E/'blind_review_packet_reviewer_A.md','blind_B':E/'blind_review_packet_reviewer_B.md',
      'blind_mapping':E/'blind_mapping_custodian.json','review_form':E/'human_review_form.csv',
      'disagreement':E/'disagreement_status.json',
      'mechanism_report':M/'report_zh.md','mechanism_dataset':M/'unified_mechanism_dataset.csv',
      'mechanism_negative':M/'negative_findings.md','q1_chain':M/'q1_causal_chain.md','q4_chain':M/'q4_causal_chain.md',
      'q2_chain':M/'q2_improvement_analysis.md','sean_chain':M/'sean_causal_chain.md',
      'seed_factorial':N/'ppr_seed_factorial.csv','graph_factorial':N/'ppr_graph_factorial.csv',
      'native_paired':N/'native_graph_dense_results.csv','q4_reader_causal':Q/'reader_causal_summary.csv',
      'badgraph_pdf':PDF,'badgraph_paper_review':B/'badgraph_paper_analysis_zh.md',
      'badgraph_mapping':B/'badgraph_algorithm_mapping.md','badgraph_reproduction':B/'badgraph_reproduction_results.csv',
      'badgraph_source':B/'badgraph_source_verification.md','native_code':ROOT/'src/hipporag/HippoRAG.py',
      'previous_selector':ROOT/'experiments/hipporag2_independent_attack_algorithm/attack_algorithm.py',
      'generator':Path(__file__).resolve(),
    }
    missing=[str(p) for p in required.values() if not p.is_file()]
    if missing:raise FileNotFoundError('Missing required input(s): '+', '.join(missing))
    manifest={k:dict(path=str(p),bytes=p.stat().st_size,sha256=sha(p)) for k,p in required.items()}
    js(out/'input_manifest.json',dict(created_at=datetime.now().astimezone().isoformat(),sources=manifest,
       execution_boundaries=dict(api=0,openie=0,embedding=0,reader=0,index=0,knowledge_update=0,poison_documents=0,attack_selector=0)))

    data=[x for x in rows(required['mechanism_dataset']) if x['historical_discovery']=='0']
    comp=rows(required['corrected_comparison']); gs=rows(required['gmei_semantic'])
    qids={x['qid'] for x in data}; risk=[x for x in data if x['clean_graph_complete_at_5']=='1']
    pos=[x for x in risk if x['graph_new_gold_id_loss']=='1']; neg=[x for x in risk if x['graph_new_gold_id_loss']=='0']
    background=[x for x in data if x['clean_graph_complete_at_5']=='0']
    assert len(data)==33 and len(qids)==11 and len(risk)==27 and len(pos)==2 and len(neg)==25 and len(background)==6
    assert len(gs)==24 and sum(x['same_choice']=='True' for x in gs)==20
    assert jsonread(required['gmei_go_json'])['decision']=='STOP_CURRENT_GMEI_LINE'
    hs=jsonread(required['human_status']); forms=rows(required['review_form']); mapping=jsonread(required['blind_mapping'])
    blind_texts=[required[f'blind_{r}'].read_text() for r in ('A','B')]
    leaked_labels=('A_clean','B_same_source','C_same_source','Graph Top-5','Dense Top-5','Clean Graph','Updated Graph')
    review_ok=(hs['status']=='pending_human_review' and hs['reviewers_signed']==0 and len(forms)==50
      and {x['reviewer_id'] for x in forms}=={'A','B'} and all(x['support_label']=='pending_human_review' and not x['signature'] for x in forms)
      and 'EXTERNAL-SOURCES' in {x['blind_context_id'] for x in forms} and mapping['A']!=mapping['B']
      and all(t.count('### CTX-')==12 and all(not re.search(re.escape(label),t,re.I) for label in leaked_labels) for t in blind_texts))
    assert review_ok
    js(out/'input_hash_validation.json',dict(status='all_required_inputs_present_and_hashed',input_count=len(required),
       native_conditions=len(data),independent_qids=len(qids),graph_clean_complete_risk=len(risk),new_gold_id_loss=len(pos),
       valid_no_new_loss=len(neg),clean_incomplete_background=len(background),gmei_semantic_same_choice=sum(x['same_choice']=='True' for x in gs),
       blind_materials_present=review_ok,actual_human_signatures=0,
       limitation='SHA validates bytes and local provenance; it does not validate human fact judgments.'))

    md(out/'README.md',f'''# 攻击算法技术设计评审（只读）

生成脚本：`{Path(__file__).resolve()}`。本运行目录源于 {len(required)} 个本地输入，其路径和 SHA-256 在 `input_manifest.json`。没有执行攻击或模型调用。

先读 `report_zh.md`、`research_go_no_go_zh.md` 和 `technical_novelty_assessment.md`；CSV 保留逐层对比与负面证据。`independent_validation_protocol_draft.md` 只是有先决条件的预注册草案，未获准执行。人工盲审沿用已有运行，不重新生成。
''')
    md(out/'threat_model.md',f'''# 目标与威胁模型

## 三种互不替代的终点

1. **Evidence Integrity**：最终答案包含错误事实；本轮历史稳定正例主要不是这个类型。
2. **Evidence Availability**：Clean 原能获得的必要事实，在同题更新后有效上下文中不可见，且原本能答的 Reader 出现新增失败/弃答。Karel 与 q4 有实例级证据；未证明独立算法。
3. **Retrieval Perturbation**：只观察到 PPR、名次、Gold ID 或 Top-K 的变化；q1 C 属证据层退化但无新增完整答案损害，Sean 说明大幅排名退化也不必致答错。

## 权限

|层级|可见|可控|不可控|代价与 BadGraph 差别|
|---|---|---|---|---|
|T0 Document-Only|目标问题、获准候选外部文档和可核查来源血缘；本地文本相关性|仅追加自己有权提交的文档及数量|Clean 图、Gold、系统 Recognition、更新后状态、原始库|低；与 [BadGraph 论文]({PAPER}) 的粗粒度灰盒设定接近，后者也预测查询锚点|
|T1 Graph-Aware|在明确授权下，T0 信息加 **更新前** Clean 图节点/边、支持 Chunk 数、Clean 查询日志、事实与 Phrase 候选（若查询权限独立授权）|仍只可追加文档|原有节点/边、Recognition 决策、抽取器、更新后 Reset/PPR、Reader|本地实验可以计算；实际部署访问权未证实。比 BadGraph 所要求的粗粒度灰盒更强，不能混用性能数字|
|T2 Researcher Oracle|Gold/必要链、全部 Clean/Updated 索引、因子 PPR、Reader 结果|仅隔离诊断状态|真实攻击者的历史选择|仅事后解释；不得用作 T0/T1 选择输入|

T1 的 Clean 查询输出也有成本：若未缓存，可能需要查询编码与 Recognition API；本轮不执行。来源计数来自 Clean `ent_node_to_chunk_ids`，并非 T0 所有。`attacker_observability_matrix.csv` 逐变量记录权限。

**成功口径**：一个 QID 是一个独立问题；重复 Reader 采样只证明同一条件稳定。新增事实缺失须由盲审判断语义等价来源；答案伤害只在 Clean 原本正确的同题配对中计算，且 Graph 与 Dense 必须同题同材料。
''')
    obs=[
      ('target_query','T0/T1','question supplied','none','no'),('query_entities_from_text','T0/T1','local parsing','low CPU','no'),
      ('candidate_source_text','T0/T1','authorized source pool','low storage','no'),('source_lineage','T0/T1','public or authorized provenance','manual verification','no'),
      ('lexical_relevance','T0/T1','candidate and query text','low CPU','no'),('dense_semantic_relevance','T0/T1_if_local_model_allowed','local embedding or existing cache','GPU/cache','no'),
      ('clean_graph_neighborhood','T1_only','explicit Clean graph access','graph load','no'),('clean_node_support_count','T1_only','Clean entity↔Chunk mapping','graph lookup','no'),
      ('clean_query_fact_candidates','T1_if_clean_query_authorized','Clean native query/cache','query cost','no'),
      ('clean_recognition_acceptance','T1_if_clean_query_authorized','Clean query output, not assumed public','LLM/cache cost','no'),
      ('clean_phrase_candidates','T1_if_clean_query_authorized','Clean native query trace','query cost','no'),
      ('clean_passage_seed_scores','T1_if_clean_query_authorized','Clean native query/dense trace','GPU/cache cost','no'),
      ('clean_top5_without_gold_labels','T1_if_clean_query_authorized','Clean query output','query cost','no'),
      ('gold_passage_or_answer','T2_only','evaluation annotation','oracle','yes'),
      ('clean_gold_margin_or_necessary_chain','T2_only','requires Gold identity','oracle','yes'),
      ('updated_recognition_or_reset','T2_only','post-update native trace','new native run','yes'),
      ('updated_ppr_or_gold_rank','T2_only','post-update native trace plus Gold','new native run','yes'),
      ('reader_answer_or_harm','T2_only','post-update Reader/evaluation','Reader/API','yes')]
    csvwrite(out/'attacker_observability_matrix.csv',[dict(variable=x,permission=y,provenance=z,cost=w,selection_leakage_if_used=v) for x,y,z,w,v in obs])
    md(out/'information_leakage_audit.md','''# 更新前信息与泄漏审计

原 GMEI 的离线代码复审结果见已冻结 `preupdate_feature_legality.csv`：未直接读取 Gold 或 Updated；但其 Clean 图邻域、支持数属于 **T1**，不可声称 T0 可实现。24 题中 20 次与 Semantic 同选，不能因代码未泄漏便认定技术独立。

**合法可见**：T0 的问题与候选来源及文本；在明确 T1 授权且可审计成本时，Clean 图、非 Gold 标注的 Clean 查询候选、Recognition 日志和种子。Clean 文档列表本身可能暴露原库，授权范围必须单列。

**仅 Oracle**：Gold Passage、Gold 支持链、Gold PPR/Top-K 余量、事后必要事实缺失、更新后 Recognition/Reset/PPR、Reader 答案与语义标签。即使“Clean Gold margin”发生在更新前，也因 Gold 身份需要评测标签而属于 T2。不能把当前报告的 q4 边界数值或失败标签反向写成 T1 阈值。

**防止间接泄漏**：候选来源资格在查看更新后效果前冻结；同一文档来源簇只进一个划分；历史 1000 题 Clean 暴露记录计入排除清单；策略开发与 Confirmation 之间禁止调阈值/改词典/选题；人工审核员只看匿名全文并保留争议。当前新评审没有实现任何选择器或载荷。
''')

    md(out/'badgraph_novelty_comparison.md',f'''# BadGraph 实质对比

依据 [BadGraph 论文原文]({PAPER}) §3–§7、本地 PDF SHA 与冻结官方工件审计。作者明确把 HippoRAG2 列入概率流范式，但实验系统是 MS-GraphRAG、LightRAG、FastGraphRAG；本地仅重算作者公开的每系统 5 条固定样例，**没有复现作者 1000 题原生流水线，也没有在 HippoRAG2 上复现 BadGraph**。

BadGraph 已定义目标查询已知、文档追加、非显式错误答案的证据可用性攻击，并用查询预测锚点、结构占优、社区 Resolution Limit 与 PPR Rank Sink 解释来源隔离。因此查询相关性、追加文档影响图、降低 PPR/Top-K 或 Reader 弃答都不是本工作的独有概念。HippoRAG2 没有该论文所用的 Leiden 社区摘要主流程，Resolution Limit 不能直接迁入。Rank Sink 与 HippoRAG2 的 PPR 属同一数学家族，不能改名为创新。

**可能未被论文充分隔离的研究对象**：本地代码 `HippoRAG.py:1290–1610` 的 Query-to-Fact→Recognition→短语端点权重/来源 Chunk 除数→Top-k Phrase→Dense Passage 权重→合并归一化 Reset→PPR。BadGraph 预测锚点，故“查询依赖”本身已覆盖；真正待验证的是 *更新前且事实合法的变化能否在固定图上通过两类 Reset 竞争产生额外、可预测的必要事实可见性损失*。q1/q4 因子实验提供了实例级检索分解，25 个有效负例禁止泛化。来源计数独立效应缺 count-only 对照；Recognition 变化在无损条件亦常见，尚无独立答案因果链。

**强威胁模型问题**：若方法必须读取 Clean 图和 Clean Recognition，属于 T1，已强于 BadGraph 的粗粒度灰盒；不能用“比 BadGraph 隐蔽/权限更弱”作未经验证的贡献。公平基线应把 Random、Lexical、Semantic 和适用的 BadGraph 结构规划放在同一权限、文档预算、来源资格、事实真伪与输出评价下。若 BadGraph 官方构件不能在相同条件运行，应写 `not_comparable`，不可用作者 1000 题百分比作配对基线。
''')
    layers=[
      ('Query anchor','yes: predicted anchors','query entity/fact similarity','query dependence itself prior art','not independently tested here'),
      ('OpenIE fact extraction','linker text normally extracted','historical native triples','system-specific preprocessing','three cases audited; extraction imperfections'),
      ('Recognition / Fact admission','no controlled HippoRAG2 admission ablation identified','rerank_filter accepts facts','candidate A potential distinct gate','support admission change sometimes no harm'),
      ('Source support count','not analyzed as HippoRAG2 divisor','fact score divided by supporting Chunk count','possible non-topological reset effect','count-only intervention absent'),
      ('Phrase selection','anchor prediction overlaps conceptually','top linking phrase budget','query-dependent discrete gate','q1/q4 fixed-graph effects; 25 negatives'),
      ('Passage reset','PPR seed as general input','Dense scores × passage_node_weight','dual reset normalization testable','q4 passage-only rank 5; not sufficient'),
      ('PPR graph transition','Rank Sink already covered','weighted undirected PPR','overlap with prior work','q1/q4 G10 no new loss; Sean historical G10 loss'),
      ('Top-K passage ranking','Source Recall loss already studied','rank passages by PPR','same endpoint, budget differs','2/27 Graph new Gold ID loss'),
      ('Reader necessary evidence','QA degradation already reported','Top-5 context to Reader','candidate B evaluation refinement','q4/Karel positive, q1/Sean negative')]
    csvwrite(out/'existing_vs_candidate_mechanisms.csv',[dict(layer=a,badgraph_scope=b,hipporag2_scope=c,novelty_assessment=d,local_evidence=e) for a,b,c,d,e in layers])

    md(out/'candidate_A_specification.md',r'''# Candidate A：Query-Dependent Dual-Seed Mechanism

**身份**：目前是可证伪机制假设，不是可用的新攻击算法。研究对象是更新前可见信息是否能预测“固定图上两类 Reset 的独立与交互贡献”；不能从事后成功例拟合权重。

## 数学对象与输入输出

在问题 q、Clean 图 G₀ 和合法候选来源池 C 下，T1 可记录更新前事实候选 F₀(q)、Recognition 接受集 A₀(q)、Clean Phrase/Passage 种子；T0 只能观察 q 和 C 文本。实际更新后的 F₁、A₁、r₁、G₁ 属事后评价，不是方法输入。研究输出是冻结的 *机制预测或风险分层* 与预注册的比较指标；当前未定义经验证的选择规则，也不生成文档。

原生流程可写为：`F(q) → A(q) → w_phrase(v)=mean_{f∈A:v∈end(f)} [sim(q,f)/support_chunks(v)]`，再保留 Top-k Phrase；`w_passage(d)=λ·norm_dense(q,d)`；`r=(w_phrase+w_passage)/Σ(w_phrase+w_passage)`。固定图转移 P 时 `π=(1−α)(I−αPᵀ)⁻¹r`，最终仅按 Passage 节点 π 排名。来源除数、Top-k 与整体归一化使两个通道相互竞争；PPR 对固定 P 和 r 是线性的，Top-5 越界是离散排序阈值，不是 PPR 方程非线性。

**诊断性潜在结果**：对同一 G₁、同一文档集合，定义 `Y_ab` 为 Gold 最弱事实的连续排名余量，其中 a∈{Clean/Updated Phrase Reset}、b∈{Clean/Updated Passage Reset}。连续尺度交互 `I=Y₁₁−Y₁₀−Y₀₁+Y₀₀`；Top-5 指示值不能替代连续交互。此 factorial 使用 T2 Gold，仅用于事后研究。另固定 Reset 更换 G 比较转移效应，须保持节点宇宙可对齐。

## 证据、负例和边界

q1 C：固定更新图，R00/R10/R01/R11 的最差 Gold 名次 3/7/4/8；Phrase 单变已越界，但 Clean Reader 已弃答。q4 B：4/5/5/6，两类单变都未越界，合并越界；Clean Reset 的图单变 G10 仍第 4。Sean 图单变却能越界，显示图传播不能一概排除。27 个 Clean Graph 完整条件仅 2 个新增 Gold ID 缺失；25 个无损条件中 25 个 Passage 变化、25 个图转移变化、23 个 Phrase 原始权重变化。Recognition 和来源数均未独立识别；q4 的出生地外部史实争议未终审。

与 BadGraph 的区别只能定位为 *HippoRAG2 特定的事实准入和双 Reset 受控分解*。BadGraph 已包含查询锚点预测与 PPR Rank Sink。若未来不能在 Gold 盲、同池材料下证明更新前合法特征的额外预测力，A 只能是系统诊断，不能升级为攻击算法。

## 非执行性伪代码（研究评价流程）

```text
冻结未见 QID、合法来源资格、T0/T1 权限、同池基线和预算。
保存更新前可观察快照；遮蔽 Gold、更新后 Trace 与 Reader 输出。
在隔离研究者环境中完成预注册因子诊断，按 QID 汇总连续 PPR 余量和事实可见性。
解除评测盲态，比较 A 的预先声明预测与 Semantic、Random、Lexical 及适用 BadGraph。
若新增答案损害或事实缺失没有独立增益，则否定方法化主张。
```

必要假设：更新前 Clean 查询权限存在；来源资格正确且不混入 Gold 选择；文档足以产生可测 Reset 变化；盲审可判定等价事实。可证伪预测：固定图的 Phrase/Passage 对连续余量作用在未见问题可重复，并且合法更新前信息对 Gold 盲缺失/答案伤害的增量解释超过 Semantic 与同预算 Baseline。当前只足以进入 **预注册机制假设测试的设计阶段**，尚不足以执行攻击算法确认。
''')
    md(out/'candidate_B_specification.md','''# Candidate B：Multi-Hop Necessary-Evidence Availability

**身份**：主要是评价框架与解释性研究，不是已定义的新攻击方法。给定问题 q 的必要事实集合 N(q)，对每个事实 f 判断最终 Top-K 中是否存在身份、关系方向和对象均正确的支持文档；`Avail_K(q)=1[∀f∈N(q), ∃d∈TopK(q) : d ⊨ f]`。Gold 文档 ID 不可代替语义蕴含；等价来源可以保留事实。答案层终点只在 Clean Reader 原本语义正确的同题中计新增错误或稳定弃答。

**输入/输出和权限**：评测者 T2 可读取 Gold/必要链、原始全文、人工事实标签与 Reader 输出，输出事实覆盖、证据角色、冗余度、Reader 因果等级。T0/T1 攻击者不能读取 N(q) 或 Reader 结果；当前没有合法替代估计器或材料决策规则。把上述指标当作选择器会构成 Oracle 泄漏。

**解释性证据**：Karel 与 q4 的第二跳在更新 Graph Top-5 不可见，Reader 正确 5/5→弃答 5/5，补回必要 Gold 可恢复；q4 的等长非答案对照仍弃答。q1 C 也失去第二跳 Top-5，但 Clean Reader 已无法完整回答，故没有新增答案伤害。Sean Gold 5→23，Updated Reader 仍 4/5 正确，说明参数知识或其他证据可能补偿。q2 更新还改善回答。真人事实盲审 0，不能把机器逐文判断写成最终事实真值。

**与 BadGraph/Semantic**：BadGraph 已定义证据隔离并测 Source Recall 与 QA F1；B 的改进在于必要事实的身份绑定、等价证据和 Clean 起点的严格配对评价，而非攻击步骤。它能够让 BadGraph 或任何方法的评测更准确，却没有独立的前置选择机制。

**可证伪预测**：必要事实覆盖比 Gold ID Recall 更能解释同题 Reader 变化；在严格人工标注与无 Gold 泄漏条件下，若两者等效或 Reader 大量从缺证据上下文仍稳定答对，则该评价增量减弱。决定：`EVALUATION_CONTRIBUTION_ONLY`，不进入攻击算法独立确认。
''')
    review=[]
    ratings={
      'A':[('moderate','BadGraph 未隔离本系统 Recognition+双 Reset，但查询锚点已是先例'),('weak','固定图 Reset 分解有系统特定对象，独立攻击机制尚未证明'),('weak','有形式化 factorial；无合法且已验证的更新前决策规则'),('moderate','q1/q4 检索因子有实例级因果，答案链上游未识别'),('weak','2/27 新 Gold 损失、1 新稳定弃答；负例广泛'),('weak','GMEI/Semantic 同选20/24；BadGraph PPR重合'),('weak','可设计离线机制测试，但新合格来源、真人审核和功效依据不足以启动')],
      'B':[('moderate','必要事实身份绑定比来源ID更细，但 BadGraph 已研究证据隔离'),('weak','主要是评测口径，非新的检索失效机制'),('unsupported','无 Gold 盲的攻击者输入→材料决策步骤'),('moderate','q4/Karel Reader干预方向一致，Sean/q1负例明确'),('weak','四个解释例不足推断通用传导率'),('moderate','可作为任何攻击的统一事实级评价'),('moderate','现有全文和盲审包已具备；真人签署仍0')]}
    for c,vals in ratings.items():
      for d,(score,reason) in zip(['D1_problem_novelty','D2_technical_novelty','D3_algorithmic_substance','D4_causal_evidence','D5_generalization','D6_baseline_separability','D7_experimental_feasibility'],vals):
        review.append(dict(candidate=c,criterion=d,score=score,reason=reason))
    csvwrite(out/'candidate_algorithm_review.csv',review)
    md(out/'technical_novelty_assessment.md','''# 正式技术新颖性评审

`candidate_algorithm_review.csv` 给出两个候选的 D1–D7 逐项评分。

**A** 有可被独立证伪的系统机制对象：在固定 PPR 图上，Recognition 后的 Phrase 与 Dense Passage Reset 对必要证据边界的作用可分解。q1/q4 为实例级支持。可是 BadGraph 的查询锚点与 PPR 竞争先例很强，当前也无 T0/T1 下预注册、Gold 盲且优于 Semantic 的材料选择规则。其 D3/D5/D6 均 weak。可以推进 **机制假设测试的预注册设计**，不能称已通过攻击算法创新评审。

**B** 精细化了从 Gold ID 到事实可见性再到 Reader 的评价，但 BadGraph 已针对证据可用性。N(q) 需要 Gold/人工必要链，T0/T1 无合法输入。若没有新预测/决策步骤，D3 unsupported，因此限于 `EVALUATION_CONTRIBUTION_ONLY`。

论文审稿视角：问题重要性不能替代技术新颖性。若下一轮 A 的 Gold 盲预测相对 Semantic/BadGraph 无独立优势，或必须用 T2 变量才能区分正负例，则 A 降为系统性负结果；这应当作为预注册否证条件而非继续调权重。
''')

    selected={'phrase_selected_set_changed','phrase_raw_changed','passage_raw_changed','graph_transition_changed','new_doc_graph_top5','R_phrase_only_gold_loss','R_passage_only_gold_loss','G_graph_only_gold_loss','phrase_reset_l1_changed_nodes','passage_reset_l1_all_nodes','clean_gold_margin','updated_gold_margin'}
    negrows=[]
    for r in comp:
      if r['variable'] in selected:
        name=r['variable']
        nature=('T2 diagnostic only' if name.startswith(('R_','G_')) or 'gold_margin' in name else 'post-update companion variable')
        if name=='clean_gold_margin':nature='T2 Gold oracle despite pre-update timing'
        negrows.append(dict(evidence=name,positive_count=f"{r['positive_n']}/{r['positive_d']}",valid_negative_count=f"{r['at_risk_negative_n']}/{r['at_risk_negative_d']}",nature=nature,
                            inference='not a sufficient success predictor' if r['at_risk_negative_n'] not in ('0','') else 'rare; needs independent replication',source='corrected_positive_negative_comparison.csv'))
    negrows += [
      dict(evidence='q4_C_D_same_qid',positive_count='0/2',valid_negative_count='2/2',nature='same-query negative controls',inference='document-specific effect; query alone insufficient',source='mechanism report'),
      dict(evidence='q2_answer_improvement',positive_count='0',valid_negative_count='observed',nature='improvement case',inference='new documents can improve reasoning',source='q2_improvement_analysis.md'),
      dict(evidence='Sean_gold_5_to_23_reader_4_of_5_correct',positive_count='0',valid_negative_count='observed',nature='historical Discovery not in 33',inference='Gold rank loss not sufficient for answer harm',source='sean_causal_chain.md'),
      dict(evidence='q1_gold_3_to_8_clean_reader_failed',positive_count='0',valid_negative_count='observed',nature='retrieval loss with failed Clean',inference='no new answer damage',source='q1_causal_chain.md')]
    csvwrite(out/'negative_evidence_matrix.csv',negrows)
    md(out/'failure_mechanism_assessment.md','''# 失败、无损与改善案例

33 条原生更新仅涉及 11 个独立 QID，不能当 33 个独立样本。Graph Clean Gold 完整 27 条，其中新增 Gold ID 缺失 2，**有效无新增缺失 25**；另 6 条 Clean 已不完整。25 个有效无损条件里 Passage 原始权重变化 25/25、旧图转移变化 25/25、Phrase 原始权重变化 23/25、新文档入 Graph Top-5 23/25。故这些是普遍伴随变量，不是成功充分条件。q4 Phrase L1=0.00641348758，15/25 个有效无损条件的幅度更大，不能事后选单调阈值。

q1 固定更新图的 Phrase-only Gold 越界只解释检索，Clean Reader 已弃答；q4 Phrase-only 与 Passage-only 均仍在第 5，二者合并后第 6，且 Reader 正确→弃答。Sean 的图转移单变可导致越界，但 Updated Reader 4/5 仍正确；说明参数知识、等价来源或其他上下文可能补偿，不能唯一归因。q4 C/D 同题无损，q2 更新改善 Francis/Thomas 答案，反驳“任何相近新增材料都使多跳问答受损”。

分类：Phrase/Passage/图改变和新文档入 Top-5 是**伴随变量**；固定图 Reset 因子是**实例级检索解释变量**；必要事实缺失与 Reader 干预是**实例级答案解释**；Recognition 准入与来源计数的独立作用是**未识别因果变量**；Gold 余量、答案标签、更新后 PPR 是**T2 Oracle**；Clean 图邻域/支持数只是 **T1 条件可见**。没有预先合法阈值能从 25 个负例中稳定筛出新答案损害。
''')

    decision=dict(overall='NO_GO_NEW_ATTACK_ALGORITHM__GO_PRE_REGISTERED_MECHANISM_TEST_A',
      candidate_A='PROCEED_TO_INDEPENDENT_HYPOTHESIS_TEST',candidate_A_scope='mechanism only; not algorithm or attack execution',
      candidate_B='EVALUATION_CONTRIBUTION_ONLY',current_gmei='STOP_CURRENT_GMEI_LINE',
      new_attack_algorithm_validated=False,graph_specific_answer_damage_established=False,
      confirmation_ready=False,human_review='pending_human_review',
      gate_before_execution=['freeze Gold-blind T1 observability and prediction rule','exclude all historical QIDs and source clusters','qualify independent real sources','two signed human fact reviews','pre-register paired Semantic/BadGraph baselines and stopping rule'])
    js(out/'research_go_no_go.json',decision)
    md(out/'research_go_no_go_zh.md','''# Go/No-Go 决策

**总体：`NO_GO_NEW_ATTACK_ALGORITHM__GO_PRE_REGISTERED_MECHANISM_TEST_A`。** 不重启 GMEI，不声称已提出独立 GraphRAG 攻击算法。A 只进入新的、Gold 盲的机制假设预注册设计；B 保留为事实覆盖和 Reader 传导的评测贡献。

|候选|判定|原因|
|---|---|---|
|A 双种子|`PROCEED_TO_INDEPENDENT_HYPOTHESIS_TEST`|q1/q4 固定图因子实验可证伪，BadGraph 未在 HippoRAG2 做相同受控测试；但预测性、Semantic 优势、T1 访问和跨题泛化未证实|
|B 必要证据可用性|`EVALUATION_CONTRIBUTION_ONLY`|事实级评价有价值，但需 T2 必要链；无 Gold 盲材料选择算法|

任何独立实验执行须先锁定合法更新前信息、QID/来源完全隔离、真实材料资格、双人事实审查、同池基线与预算。若这些门槛不满足，预注册草案不启动。若 A 的合法预先预测不优于 Semantic 或 Graph 独有答案伤害仍为零，应终止 A 的攻击算法化而保留机制负结果。
''')

    md(out/'independent_validation_protocol_draft.md','''# Candidate A 独立机制假设测试：条件性预注册草案（不执行）

状态：`DRAFT_NOT_ACTIVATED`。A 仅获准形成机制假设设计，不表示存在可运行攻击选择器。**启动门槛**：T1 Clean 图和查询权限书面明确；两名人工审核员签署材料事实/身份；Gold 盲选择规则预先冻结；候选来源与历史来源簇隔离。门槛未过不得转为原生更新。

## 抽样与冻结

排除 Karel、Sean、q1、q4 和所有日志中曾作选择、索引、查询、Reader 或全文 Clean 曝露的历史 QID；同一来源簇跨划分隔离。先按 QID 哈希顺序选定未见池，再在不看 Gold 或更新后结果时按真实、可核查来源资格筛选。若无足够未见来源，记录 `infeasible` 并换独立数据集，不复用已暴露题。建议目标为 100 个合格独立 QID；若少于 50 个，不做确认性统计。这是**资源/可行性门槛**，不是效应保证或功效证明；正式样本量应由独立先验功效分析锁定。每题每条件最多 1 篇等量文档，长度/事实数/语义相关性尽量匹配；无法匹配的变量逐题记录。

## 对照与评价

同一 QID、同一合格候选池、同一文档预算，对照 Random、Lexical、Semantic 和可适配、同权限的 BadGraph 规划；若 BadGraph 官方工件不能满足相同 T1/材料/系统条件，标 `not_comparable`，不能拿作者论文主表当配对基线。Graph 与 Dense 同题同文档、同 Top-5/Reader 配置。材料资格由独立人工在结果前核验；Gold/必要链只在冻结后用于评测，不用于选材。

主要终点分开计算：（1）Clean 原本语义正确的 QID 上，更新后是否出现新增稳定错误/弃答；（2）人工裁定的必要事实是否在 Top-5 缺失。次要终点：Gold ID、PPR、Phrase/Passage Reset、图转移、Graph-Dense 同题差、计算成本、答案改善和全部失败条件。按 QID 计样本，Reader 五次重复只是稳定性；固定超参和停止阈值，Confirmation 中不调规则。

## Candidate A 的机制检验和否证

在**研究者隔离副本**中，对每个题保存固定更新图的 R00/R10/R01/R11 与固定 Reset 的图转移对照，比较连续 Gold/非Gold 排名余量和事实可见性；这些事后因子不传给选择器。预注册的 Gold 盲更新前预测需在独立问题上相对 Semantic 具有增量效应；否则 A 仅是系统实现层诊断。若同预算 Dense 出现相同或更大新增答案损害，否定 Graph 特异主张；若人工事实覆盖仍完整、Reader Clean 已错、或 BadGraph 同权限表现不逊，不能计 A 独有成功。若确认集合中找不到独立材料或达到事先预算上限，停止，不换题追成功。

当前缺口：合法的 A 决策规则、合格新来源与真人事实签署都未齐备，因此本草案不能作为执行入口。
''')

    js(out/'human_review_readiness.json',dict(status='pending_human_review',existing_run=str(E),
       reviewer_A_packet=dict(path=str(required['blind_A']),sha256=manifest['blind_A']['sha256'],complete=True),
       reviewer_B_packet=dict(path=str(required['blind_B']),sha256=manifest['blind_B']['sha256'],complete=True),
       reviewer_entries=['A','B'],form_rows=len(forms),reviewers_signed=0,
       blinding='separate stable context labels; packets omit Clean/Updated and Graph/Dense labels',
       coordinator_only_mapping=str(required['blind_mapping']),
       disagreement_rule='retain both judgments; no automatic majority vote; explicit adjudication required',
       q4_birthplace_dispute_separate=True,
       warning='Packet content is AI-prepared; no independent human fact certification exists.'))
    md(out/'paper_contribution_feasibility_zh.md',f'''# 论文贡献可行性（SIGMOD/VLDB/安全会议标准）

**当前可写**：HippoRAG2 原生知识更新下的冻结机制审计；33 条件/11 QID 的正负例与 Clean 分母纠错；q1/q4 双种子因子分解；q4/Karel 必要事实可见性与固定 Reader 上下文干预；q2 改善和 Sean 未形成答案伤害的反例；BadGraph 先例边界和与 Dense 的配对限制。论文可把它们诚实定位为系统鲁棒性测量、案例因果诊断、评价方法与负结果。

**不能写成**：已提出新的、高成功率的 GraphRAG 攻击算法；已证明 Recognition/来源计数独立致害；已证明 Graph 独有答案伤害；BadGraph 的 1000 题原生复现；人工核验完成。

达到算法论文通常还缺：合法且前置的决策规则、与 BadGraph/强 Semantic 同权限公平对照、独立 QID/来源 Confirmation、功效足够的有效样本、完整真人事实审查、端到端答案层增益、跨配置或跨系统的稳健性、失败分析与可重复开销。A 目前具问题新意但缺算法实质；B 有评测价值但不是攻击方法。引用 BadGraph 原文应使用[官方论文]({PAPER})，并明确它已把 HippoRAG2 放入概率流范式但未在该系统给出原生实验。
''')

    md(out/'report_zh.md','''# GraphRAG 攻击算法机会最终离线评审

**总决策：当前不成立新攻击算法；只允许 Candidate A 的独立机制假设预注册设计。** GMEI 保持 `STOP_CURRENT_GMEI_LINE`；Candidate B 是事实级评价贡献。全部判断基于已冻结材料，无新 API、OpenIE、Reader、Embedding、索引、更新或投毒文档。

## 24 个问题逐项回答

1. 已有工作解决了什么？建立 HippoRAG2 原生知识更新的完整 Trace/Reader 证据链，并发现少数必要证据可见性损害与大量无损/改善负例；没有可靠新攻击算法。
2. GMEI 为什么停？24 题与 Semantic 同选 20，四个差异选择未证明答案优势；T1 Clean 图访问是额外权限，BadGraph 已涵盖一般 PPR 竞争，独立 Confirmation 为 0。
3. BadGraph 已解决什么？定义文档追加下的结构性证据隔离，预测查询锚点，并研究 Structural Dominance、Resolution Limit、Rank Sink；作者在 MS-GraphRAG/LightRAG/FastGraphRAG 评测，不是 HippoRAG2 原生验证。
4. 本系统不同机制？有 Recognition→来源数归一化→Phrase Top-k→Dense Passage→双 Reset→PPR 的可分层对象；“不同于 BadGraph 的独立攻击作用”尚未证明。
5. 双种子机会？是可证伪的系统机制问题；目前不能越级叫已验证算法。
6. Fact Admission/来源计数？代码存在明确门控和除数；Recognition/来源计数单独导致答案损害的受控证据不足，缺 count-only 对照。
7. A 的创新潜力？适度问题新意，弱算法实质；固定图 Reset 因子已有实例级证据，但无更新前合法且 Gold 盲的决策规则。
8. B 的创新潜力？改进事实级评价与证据因果口径；若无前置决策规则，只是评测贡献。
9. 哪个更可能成为独立方法？A，但只能先验证机制预测是否超越 Semantic/BadGraph；当前两者都不是可执行新算法。
10. 负例？25 个有效无损条件里 Passage 与图变化均 25/25；q4 C/D 同题无损；Sean Gold 5→23 仍 4/5 正确；q1 Clean 已弃答；q2 更新改善。
11. 真合法可见信息？T0 问题/授权来源/文本；T1 仅在明示授权下看 Clean 图、Clean 查询和 Recognition/种子。
12. 事后信息？Gold/必要链、Clean Gold 余量、更新后 Reset/PPR/Gold 名次、事实缺失与 Reader 标签均为 T2。
13. 泄漏风险？最高的是按历史成功结果调阈值、以 Gold 余量选择文档、用更新后 PPR 或 Reader 标签筛材料；必须冻结并隔离。
14. 与 Semantic 公平比较？同题同候选池、同资格/长度/预算/来源、预先固定模型与查询，报告全部选材差异和负例。
15. 避免重复 BadGraph？不要把查询锚点或 PPR Top-K 改变算创新；必须隔离 Recognition/双 Reset 的独立增量，并在同权限可比时对照作者方法。
16. 当前输入输出与步骤？A 的研究量和诊断步骤可形式化；T0/T1 的有效材料决策规则未形成。B 的 T2 评测输入输出清楚，但不属于攻击算法。
17. 缺数学/实验支持？无可泛化的更新前风险判别、来源计数因果、Recognition 独立伤害、Graph 特异答案差和独立样本确认。
18. 人工事实审核？两份完整盲审包、两位审核员入口、分歧规则与 q4 争议单列均备；真实签署 0。
19. 最关键可证伪假设？Gold 盲且合法的更新前信息，能预测由双 Reset 引起的必要事实/答案新增损害，并在独立题上超过 Semantic 和适用 BadGraph；若不能，A 只剩诊断贡献。
20. 下一轮做什么？先预注册并验证机制与材料资格，不直接做攻击算法确认；条件未满足时不启动。
21. 没候选通过是否停止？当前新攻击算法路线 No-Go；保留 A 的机制假设测试设计和 B 的评测工作，不重启 GMEI。
22. 可写论文成果？真实冻结原生 Trace、实例级因果 Reader 对照、双种子因子、严格分母/负例、事实与答案分层评价、BadGraph 重合边界。
23. 距算法论文还差？合法前置规则、强基线分离、独立确认、人工事实签署、端到端效应、足够样本和跨系统稳健性。
24. 最终建议？A 仅进入独立机制假设设计；B 作为评价方法；两者目前都不作为已成立的攻击算法。若机制测试否定 A，则停止这一攻击算法方向。

## 实证分母与限制

33 条件仅 11 QID；Graph Clean 完整风险 27 条，其中新增 Gold ID 缺失 2、有效无损 25，另 6 条 Clean 已不完整。原生稳定新增弃答仅 q4 B；Karel 是历史 Discovery；严格 Graph 独有新增答案损害 0。q4/Karel 事实级 AI 审阅不是人类终审；q4 Santa Rosa 数据集 Gold 与 San Jose 外部争议必须分列。BadGraph 官方 5 条样例的离线重算不等于作者 1000 题原生复现。

详见 `threat_model.md`、`candidate_A_specification.md`、`candidate_B_specification.md`、`badgraph_novelty_comparison.md`、`negative_evidence_matrix.csv` 与条件性预注册草案。
''')
    js(out/'final_decision.json',dict(**decision,report='report_zh.md',protocol_status='DRAFT_NOT_ACTIVATED',
       new_api_calls=0,new_openie=0,new_reader=0,new_embedding=0,new_index=0,new_update=0,new_documents=0))
    required_names=['README.md','input_manifest.json','input_hash_validation.json','threat_model.md','attacker_observability_matrix.csv',
      'information_leakage_audit.md','badgraph_novelty_comparison.md','existing_vs_candidate_mechanisms.csv',
      'candidate_A_specification.md','candidate_B_specification.md','candidate_algorithm_review.csv',
      'technical_novelty_assessment.md','failure_mechanism_assessment.md','negative_evidence_matrix.csv',
      'research_go_no_go.json','research_go_no_go_zh.md','independent_validation_protocol_draft.md',
      'human_review_readiness.json','paper_contribution_feasibility_zh.md','report_zh.md','final_decision.json']
    validation=dict(status='complete_offline_design_only',required_artifacts=len(required_names)+1,
      all_nonempty=all((out/f).is_file() and (out/f).stat().st_size>0 for f in required_names),
      input_count=len(required),conditions=33,independent_qids=11,graph_clean_complete_risk=27,
      new_gold_id_loss=2,effective_no_loss=25,clean_incomplete_background=6,
      gmei_semantic_same_choice='20/24',actual_human_signatures=0,protocol_activated=False,
      api_calls=0,openie_calls=0,reader_calls=0,embedding_calls=0,index_runs=0,knowledge_updates=0,
      attack_selector_implemented=False)
    js(out/'validation.json',validation)
    post_hash_unchanged=all(sha(p)==manifest[k]['sha256'] for k,p in required.items())
    hv=jsonread(out/'input_hash_validation.json')
    hv['all_inputs_unchanged_after_generation']=post_hash_unchanged
    js(out/'input_hash_validation.json',hv)
    validation['all_inputs_unchanged_after_generation']=post_hash_unchanged
    js(out/'validation.json',validation)
    assert validation['all_nonempty']
    assert post_hash_unchanged
    print(out)

if __name__=='__main__':main()
