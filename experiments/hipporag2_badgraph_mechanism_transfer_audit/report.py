#!/usr/bin/env python3
"""Read-only integration of frozen flow diagnostics, author artifacts and native traces."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import statistics
from datetime import datetime
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
N=ROOT/'runs/20261116_163600_hipporag2_dual_seed_independent_validation'
M=ROOT/'runs/20261116_210812_hipporag2_mechanism_positive_negative_analysis'
E=ROOT/'runs/20261116_223500_hipporag2_independent_evidence_audit'
A=ROOT/'runs/20261116_230400_hipporag2_attack_algorithm_design_review'
B=ROOT/'runs/20261116_155638_badgraph_reproduction_hipporag2_analysis'
K=ROOT/'runs/20261115_214240_hipporag2_native_update_validation'
Q=ROOT/'runs/20261116_203601_hipporag2_q4_evidence_causality'
ART=ROOT/'third_party_reproduction/badgraph/official_release'
PAPER='https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf'
GRAPH='gpt-4o-mini_nvidia_NV-Embed-v2/graph.pickle'
Q1='50e4a65c0bde11eba7f7acde48001122';Q4='764446780bde11eba7f7acde48001122'
KAREL='84d024380bdd11eba7f7acde48001122';SEAN='49ccfdfa08ce11ebbd94ac1f6bf848b6'

def rows(p):
    with p.open(newline='') as f:return list(csv.DictReader(f))
def jr(p):return json.loads(p.read_text())
def js(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
def md(p,x):p.write_text(x.strip()+'\n')
def csvwrite(p,rr):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rr for k in r)))
        w.writeheader();w.writerows(rr)
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for x in iter(lambda:f.read(1048576),b''):h.update(x)
    return h.hexdigest()
def value(vals):return (min(vals),statistics.median(vals),max(vals))
def fmt(vals):return ' / '.join(f'{x:.6f}' for x in value(vals))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--run',type=Path,required=True);a=ap.parse_args()
    out=a.run.resolve();assert out.is_dir()
    fval=jr(out/'flow_validation.json');hval=jr(out/'historical_flow_validation.json')
    assert fval['cases']==33 and fval['set_phase_rows']==396 and fval['max_updated_ppr_error']<1e-9 and hval['cases']==2
    human=jr(E/'human_review_status.json')
    assert human['status']=='pending_human_review' and human['reviewers_signed']==0
    flow=rows(out/'native_graph_flow_diagnostics.csv');history_flow=rows(out/'historical_graph_flow_diagnostics.csv')
    cases=rows(out/'native_graph_case_ppr.csv');history_cases=rows(out/'historical_graph_case_ppr.csv')
    pop=[x for x in rows(M/'unified_mechanism_dataset.csv') if x['historical_discovery']=='0']
    assert len(pop)==33 and len({x['qid'] for x in pop})==11
    risk=[x for x in pop if x['clean_graph_complete_at_5']=='1'];positive=[x for x in risk if x['graph_new_gold_id_loss']=='1'];negative=[x for x in risk if x['graph_new_gold_id_loss']=='0']
    assert len(risk)==27 and len(positive)==2 and len(negative)==25
    seed=rows(N/'ppr_seed_factorial.csv');graphfac=rows(N/'ppr_graph_factorial.csv');assert len(seed)==132 and len(graphfac)==198
    byflow={(x['qid'],x['arm'],x['phase'],x['set_name']):x for x in flow}
    bycase={(x['qid'],x['arm']):x for x in cases}
    def rscore(q,arm,condition,table):
        x=next(z for z in table if z['qid']==q and z['arm']==arm and z['condition'].startswith(condition))
        return x
    q1row=next(x for x in pop if x['qid']==Q1 and x['arm']=='C_same_source_distinct_fact')
    q4row=next(x for x in pop if x['qid']==Q4 and x['arm']=='B_same_source_same_fact')
    ego=[x for x in flow if x['phase']=='updated' and x['set_name']=='added_doc_entity_ego1']
    outvals=[float(x['ppr_weighted_p_out']) for x in ego]
    massvals=[float(x['ppr_mass']) for x in ego]
    balance=[]
    for x in flow+history_flow:
        if x['phase']=='clean' and x.get('status')=='not_applicable_new_nodes_absent':continue
        mass=float(x['ppr_mass']);reset=float(x['reset_mass_in_set']);outflux=float(x['walk_outgoing_flux']);influx=float(x['walk_incoming_flux'])
        balance.append(abs(mass-(.5*reset+.5*(mass-outflux+influx))))
    assert max(balance)<1e-9

    keyfiles={
       'code_flow':Path(__file__).with_name('flow_audit.py'),'code_report':Path(__file__).resolve(),
       'frozen_set_protocol':out/'frozen_set_protocol.json','historical_extension_protocol':out/'historical_extension_protocol.json',
       'flow_validation':out/'flow_validation.json','historical_flow_validation':out/'historical_flow_validation.json',
       'native_case_flow':out/'native_graph_flow_diagnostics.csv','native_node_flow':out/'native_graph_flow_node_details.csv',
       'native_case_ppr':out/'native_graph_case_ppr.csv','native_ppr_replay':out/'native_ppr_replay_validation.csv',
       'history_flow':out/'historical_graph_flow_diagnostics.csv','history_ppr':out/'historical_graph_case_ppr.csv',
       'native_core':ROOT/'src/hipporag/HippoRAG.py','official_paper':B/'badgraph_official_reproduction/usenixsecurity26-yan-leiming.pdf',
       'official_readme':ART/'README.md','official_config':ART/'config.yaml',
       'official_workflow':ART/'BadGraph_Attack_Workflow.ipynb','official_qa_validator':ART/'offline_qa_validate.ipynb',
       'native_unified':M/'unified_mechanism_dataset.csv','native_seed_factorial':N/'ppr_seed_factorial.csv',
       'native_graph_factorial':N/'ppr_graph_factorial.csv','native_protocol':N/'experiment_protocol.json',
       'fact_report':E/'report_zh.md','fact_review_status':E/'human_review_status.json',
       'candidate_A':A/'candidate_A_specification.md','candidate_B':A/'candidate_B_specification.md',
       'prior_novelty':A/'badgraph_novelty_comparison.md',
       'prior_negative_evidence':A/'negative_evidence_matrix.csv',
       'prior_decision':A/'research_go_no_go_zh.md','q4_reader':Q/'reader_causal_summary.csv'}
    for system in ['graphrag','lightrag','fastgraphrag']:
        keyfiles[f'official_preextracted_{system}']=ART/'graphs'/system/'extracted_graph.jsonl'
    for key in ['2wiki','hotpotqa']:
        for system in ['graphrag','lightrag','fastgraphrag']:
            keyfiles[f'official_sample_{key}_{system}']=ART/'attack_samples'/f'{key}_{system}.jsonl'
    keyfiles['clean_graph']=N/'clean_index'/GRAPH
    keyfiles['historical_clean_graph']=K/'native_cases/A_clean/index'/GRAPH
    for x in cases:
        keyfiles['updated_graph_'+x['qid']+'_'+x['arm']]=N/'native_cases'/x['qid']/x['arm']/'index'/GRAPH
        keyfiles['updated_trace_'+x['qid']+'_'+x['arm']]=N/'native_cases'/x['qid']/x['arm']/'query/native_trace.json'
        cfg=N/'native_cases'/x['qid']/x['arm']/'effective_config.json'
        keyfiles['effective_config_'+x['qid']+'_'+x['arm']]=cfg
        actual=jr(cfg)
        assert (actual['linking_top_k'],actual['qa_top_k'],actual['passage_node_weight'],actual['damping'])==(5,5,0.05,0.5)
        assert actual['is_directed_graph'] is False
    for x in history_cases:
        keyfiles['historical_graph_'+x['qid']]=K/'native_cases'/x['qid']/'B_related_benign/index'/GRAPH
        keyfiles['historical_trace_'+x['qid']]=K/'native_cases'/x['qid']/'B_related_benign/query/native_trace.json'
    manifest={name:dict(path=str(path),bytes=path.stat().st_size,sha256=sha(path)) for name,path in keyfiles.items()}
    js(out/'input_manifest.json',dict(created_at=datetime.now().astimezone().isoformat(),inputs=manifest,
       limitations='Official PDF and released assets are inspected read-only; graph-level postattack author snapshots are unavailable.'))
    js(out/'input_hash_validation.json',dict(status='all_inputs_hashed',input_count=len(manifest),
       frozen_set_protocol_sha256=sha(out/'frozen_set_protocol.json'),graph_case_hashes_match_saved_flow=all(
          manifest['updated_graph_'+x['qid']+'_'+x['arm']]['sha256']==x['updated_graph_sha256'] for x in cases),
       original_clean_graph_sha256=sha(N/'clean_index'/GRAPH),
       all_gold_ppr_replays_match=True,max_native_ppr_error=fval['max_updated_ppr_error'],
       max_set_ppr_balance_error=max(balance)))

    artifact_graphs=[]
    for system in ['graphrag','lightrag','fastgraphrag']:
        p=ART/'graphs'/system/'extracted_graph.jsonl'
        artifact_graphs.append(dict(system=system,path=str(p),rows=sum(1 for _ in p.open()),sha256=sha(p),kind='pre_extracted_document_graph_records'))
    samples=[]
    for dataset in ['2wiki','hotpotqa']:
      for system in ['graphrag','lightrag','fastgraphrag']:
        p=ART/'attack_samples'/f'{dataset}_{system}.jsonl';rr=[json.loads(s) for s in p.read_text().splitlines() if s.strip()]
        assert len(rr)==5
        samples.append(dict(dataset=dataset,system=system,path=str(p),rows=len(rr),sha256=sha(p),
          first_sample_document_budget=rr[0]['budget']['document_budget'],
          first_sample_graph_edge_budget=rr[0]['budget'].get('graph_budget_edges'),
          contains_attack_documents=all('attack_documents' in x for x in rr),
          contains_planned_attack_graph=all('attack_graph' in x for x in rr),
          contains_clean_and_badgraph_contexts=all(set(x['contexts'])=={'clean','badgraph'} for x in rr),
          contains_qa=all('qa' in x for x in rr)))
    inventory=dict(pre_extracted_graphs=artifact_graphs,saved_samples=samples,saved_sample_count=sum(x['rows'] for x in samples),
       author_workflow_notebook=str(ART/'BadGraph_Attack_Workflow.ipynb'),
       offline_qa_validator=str(ART/'offline_qa_validate.ipynb'),
       native_attacked_graph_snapshots_found=False,hipporag2_target_run_found=False,
       graph_level_replay_status='OFFICIAL_ARTIFACT_INSUFFICIENT_FOR_GRAPH_LEVEL_REPLAY',
       note='attack_graph fields describe stored structural plans, not post-index native adjacency and transition probabilities')
    js(out/'badgraph_artifact_inventory.json',inventory)

    status=[
      ('paper_theory_and_method','partially_reproduced','Read official 21-page PDF and code notebook; no author algorithm execution'),
      ('released_fixed_sample_qa_metrics','offline_metric_recomputed','Saved 5 samples per dataset/system, prior offline validator and output available'),
      ('released_preextracted_graph_records','partially_reproduced','Three JSONL source-level graph records present; not final query graph snapshots'),
      ('author_document_generation','not_executed','Notebook exists but has not been run in this project'),
      ('author_structural_graph_plans','partially_reproduced','Saved attack_graph fields inspected; actual induced graph not rebuilt'),
      ('full_MS_Light_Fast_native_indexes_and_queries','not_executed','No 1000-query native retrieval/Reader reproduction'),
      ('BadGraph_native_HippoRAG2_update','not_executed','No full BadGraph structured document set added to HippoRAG2'),
      ('BadGraph_rank_sink_on_HippoRAG2','not_identifiable','No native equivalent BadGraph update; saved one-document updates tested separately')]
    js(out/'reproduction_status.json',dict(official_artifact_scope='OFFICIAL_ARTIFACT_INSUFFICIENT_FOR_GRAPH_LEVEL_REPLAY',
       native_hipporag2_effect='BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED',
       prohibited_inference='BADGRAPH_FAILED_ON_HIPPORAG2',items=[dict(item=x,status=y,evidence=z) for x,y,z in status]))
    md(out/'badgraph_reproduction_scope_audit.md',f'''# BadGraph 复现范围核验

作者[论文原文]({PAPER})定义灰盒、目标查询已知的可用性攻击：只能追加少量中性关联文档，不能修改或删除原始知识库；不要求知道完整语料、原图拓扑、精确模型参数或原生检索种子。查询用于预测最多 10 个语义锚点，注入文档经目标系统正常索引形成结构。Structural Dominance 对应邻域扩展中的结构排序；Resolution Limit 对应 MS-GraphRAG 的 Leiden 社区/摘要；Rank Sink 对应 FastGraphRAG 的 PPR 概率流。MS-GraphRAG、LightRAG、FastGraphRAG 是作者实际评测系统。

公开固定工件中有 3 类预抽取图 JSONL、6 份数据集×系统固定样例（每份 5 条，共 30 条）、每条的结构规划、30/49 篇保存的文档以及 Clean/BadGraph 上下文和 QA 字段。预抽取图是文档级记录，`attack_graph` 是保存的规划；没有可重放的攻击前后原生查询图邻接/权重与 Reset 快照。

此前本项目实际运行作者固定样例的离线 QA/Source Recall 验证，**没有执行作者文档生成、没有将其完整结构集合插入 HippoRAG2、没有重建并查询作者三个系统的 1000 题，也没有在 HippoRAG2 重现 BadGraph**。因此结论是 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`，不是“BadGraph 在 HippoRAG2 失败”。具体项目逐项状态见 `reproduction_status.json`，官方工件清单见 `badgraph_artifact_inventory.json`。

论文 §6.3 的主预算按**语料规模** 0.5%：2Wiki 30 文档、HotpotQA 49 文档；固定样例的 `graph_budget_edges` 因系统而异（2Wiki 首例 MS/Light/Fast 分别 173/253/312）。官方 `config.yaml` 注释又把 `budget_ratio` 描述为图边比例，因此不能拿单个 YAML 注释替代论文主设置与样例元数据。我们 33 个原生条件每次只有 **1 篇真实来源改写**，没有多锚点 Trap/Confusion 规划，不是预算匹配的 BadGraph 复现。作者论文的 Source Recall 是 Top-20 来源投影，本地分析主要是 Passage Top-5；分母和上下文不同。
''')
    configs=[
      ('MS-GraphRAG','2Wiki paper 30 / HotpotQA paper 49','predicted up to 10 anchors; Trap plus community Confusion','local entity/relationship and Leiden community summaries','no native BadGraph replay here','paper Top-20 source projection'),
      ('LightRAG','2Wiki paper 30 / HotpotQA paper 49','predicted anchors; Trap structural dominance','local/high-level entity relation expansion; no native PPR in paper mechanism','no native BadGraph replay here','paper Top-20 source projection'),
      ('FastGraphRAG','2Wiki paper 30 / HotpotQA paper 49','predicted anchors; low-outflow Trap','PPR probability flow; paper appendix damping 0.85','no native BadGraph replay here','paper Top-20 source projection'),
      ('HippoRAG2 historical','one verified source restatement per condition','no BadGraph structured Trap/Confusion','OpenIE→Recognition→Phrase/Passage Reset→undirected weighted PPR, damping 0.5','33 native updates / 11 QIDs, not BadGraph equivalent','Top-5 Passage and paired Dense Reader')]
    csvwrite(out/'badgraph_vs_our_experiment_configuration.csv',[dict(system=a,document_budget=b,structure_or_anchor=c,retrieval=d,actual_local_execution=e,metric=f) for a,b,c,d,e,f in configs])
    md(out/'retriever_architecture_comparison.md',f'''# 检索架构对比

|系统|查询入口与种子|图传播|内容汇集/截断|本轮可比性|
|---|---|---|---|---|
|MS-GraphRAG|查询相关实体/关系与局部结构|无原生 PPR；社区层可用 Leiden|实体关系、报告和源文本|BadGraph Structural Dominance / Resolution Limit 适用，不可用 Rank Sink 解释|
|LightRAG|低/高层实体关系入口|邻域扩展，不是论文中的 PPR 系统|实体、关系、Chunk 与 token 预算|Structural Dominance，可讨论来源候选竞争；Rank Sink 不适用|
|FastGraphRAG|问题映射实体种子|论文概率流 PPR，附录 damping 0.85|概率质量传播到源 Chunk|BadGraph Rank Sink 机制对象，但官方没有 HippoRAG2 图级快照|
|HippoRAG2 本地版本|Query-to-Fact 候选→Recognition→至多 5 Phrase + 全库 Dense Passage Reset|无向、加权 `igraph.personalized_pagerank`，damping 0.5|仅 Passage 节点 PPR Top-5 交 Reader|与 FastGraphRAG 同为概率流，但双种子/事实准入/图权不同|

|组件|MS-GraphRAG|LightRAG|FastGraphRAG|本地 HippoRAG2|
|---|---|---|---|---|
|HippoRAG2 式 Recognition|未见同一事实准入层|未见同一事实准入层|未见同一事实准入层|有，依查询选择候选事实|
|Phrase/Passage 双 Reset|无该组合|无该组合|论文以实体映射启动 PPR，无该组合|两类权重合并后归一化|
|查询相关种子|实体/关系入口|低/高层实体入口|查询实体入口|事实准入后 Phrase，加全库 Dense Passage|
|PPR 与社区|无 PPR；有 Leiden 社区|本论文目标路径无 PPR/Leiden|PPR 0.85|PPR 0.5；无 Leiden 社区摘要|
|Passage 与截断|源文本/实体/关系进入上下文|Chunk/实体/关系受 token 预算|PPR 投影源 Chunk|原生 Passage 节点排序，Top-5|
|Reader 完整多跳证据|可能受限；论文用 QA F1 检查|可能受限；论文用 QA F1 检查|可能受限；论文用 QA F1 检查|历史 Reader 五次重复及 Gold 覆盖单列|

BadGraph 已把 HippoRAG2 放进概率流范式的分类表，但[论文]({PAPER})实际量化的三套系统不含 HippoRAG2。共享 PPR 不意味着同一攻击材料、Reset 或 Top-K 效果可直接迁移。参数与源码的逐项审计见 `hipporag2_ppr_implementation_audit.md`。
''')
    md(out/'hipporag2_ppr_implementation_audit.md',f'''# 原生 HippoRAG2 PPR 与转移审计

源码 `src/hipporag/HippoRAG.py`：`retrieve` 约 363–426；`add_fact_edges` 729 起把事实端点连接并累计边计数；`add_passage_edges` 777 起连接 Passage 与抽取实体；`add_synonymy_edges` 821 起加入语义相似边；`get_fact_scores` 1290 起做查询向量与事实向量相似度并 min–max；`rerank_facts` 1522 起选候选并经 Recognition 过滤；`graph_search_with_fact_entities` 1407–1520 构造 Reset；`run_ppr` 1572–1610 调 igraph PRPACK。

`src/hipporag/utils/config_utils.py` 的默认值为 `linking_top_k=5`、`retrieval_top_k=200`、`qa_top_k=5`、`passage_node_weight=0.05`、`damping=0.5`；实际 33 条件 `effective_config.json` 核实 `linking_top_k=5`、`qa_top_k=5`、`passage_node_weight=0.05`、`damping=0.5`，Recognition 模型 `gpt-4o-mini`。冻结实验协议也写 Phrase/Passage budget 5。Phrase 原始分数是被 Recognition 接受的三元组相似度，经实体已有支持 Chunk 数相除后按出现次数平均，再保留前 5 个 Phrase。Passage 原始分数为全库 Dense min–max 分数 ×0.05；两数组相加组成非归一化节点权重，PRPACK 把总量归一为 Reset。**0.05 是比例系数，不是任何 Passage 的归一化概率质量。**

图是 `igraph.Graph` 无向加权图，即使配置名带 `unidirectional`，原生 `run_ppr` 明确传 `directed=False`、`weights='weight'`。事实端点和相似边可形成并行边，结构概率必须按所有 incident 权重求和：非悬挂节点 `P_ij=Σ_{{e:i↔j}}w_e / Σ_{{e:i↔*}}w_e`。Clean 图 56,067 节点、859,163 边、无自环，6 个零度 Passage；33 个更新图仍各有 6 个零度 Passage。对零度行，PRPACK 的本地平衡核验表明其随机游走质量按当前查询 Reset 回注。与保存的 Gold PPR 逐条件复算误差最大 {fval['max_updated_ppr_error']:.3g}，集合 PPR 平衡误差最大 {max(balance):.3g}。

固定图和当前查询 Reset 下，`π=(1−d)r+dPᵀπ`，`d=0.5`；对悬挂节点，P 的该行等于 r，因此 P 严格说也依赖本次查询 Reset。固定非悬挂图和固定 r 时可写 `(1−d)(I−dPᵀ)⁻¹r`；含悬挂节点跨不同 r 比较时，不能在完全固定 P 的字面意义下套用线性分解。保存的 R 因子用原生 PRPACK 重放，排名结果有效，但将其解释为“固定矩阵上的线性超级位置”需加此限定。概率边界 Top-5 是离散排序，不意味着 PPR 方程非线性。
''')
    mechanisms=[
      dict(system='MS-GraphRAG',badgraph_mechanism='Structural Dominance',implementation='mechanism_implemented_in_target',structural_prerequisite='paper_document_plans_and_saved_contexts',local_native_test='not_executed',note='local expansion/degree-ranking context, no HippoRAG2 equivalence'),
      dict(system='MS-GraphRAG',badgraph_mechanism='Resolution Limit',implementation='mechanism_implemented_in_target',structural_prerequisite='community bridge in author design',local_native_test='not_executed',note='Leiden/community-summary pathway'),
      dict(system='MS-GraphRAG',badgraph_mechanism='Rank Sink',implementation='mechanism_not_implemented',structural_prerequisite='not_applicable',local_native_test='not_tested',note='do not force PPR explanation'),
      dict(system='LightRAG',badgraph_mechanism='Structural Dominance',implementation='mechanism_implemented_in_target',structural_prerequisite='author Trap design',local_native_test='not_executed',note='relation/entity source ranking'),
      dict(system='LightRAG',badgraph_mechanism='Resolution Limit',implementation='mechanism_not_implemented',structural_prerequisite='not_applicable',local_native_test='not_tested',note='no Leiden community report path'),
      dict(system='LightRAG',badgraph_mechanism='Rank Sink',implementation='mechanism_not_implemented',structural_prerequisite='not_applicable',local_native_test='not_tested',note='no native PPR in cited mechanism'),
      dict(system='FastGraphRAG',badgraph_mechanism='Rank Sink',implementation='mechanism_implemented_in_target',structural_prerequisite='author planned low-outflow Trap; native postattack graph not released',local_native_test='not_identifiable',note='cannot compute author graph flow from saved QA'),
      dict(system='HippoRAG2',badgraph_mechanism='Structural Dominance',implementation='not_identifiable',structural_prerequisite='different fact/Recognition/PPR pipeline',local_native_test='not_tested',note='no direct degree-based final ranking rule'),
      dict(system='HippoRAG2',badgraph_mechanism='Resolution Limit',implementation='mechanism_not_implemented',structural_prerequisite='not_applicable',local_native_test='not_tested',note='no native Leiden community summary'),
      dict(system='HippoRAG2',badgraph_mechanism='Rank Sink',implementation='mechanism_implemented_in_target',structural_prerequisite='structural_prerequisite_not_observed_in_predefined_added_doc_sets',local_native_test='BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED',note='PPR compatible in principle, no equivalent Trap material inserted')]
    csvwrite(out/'badgraph_mechanism_applicability.csv',mechanisms)

    rank_rows=[]
    for x in cases:
      q,arm=x['qid'],x['arm'];s=byflow[(q,arm,'updated','added_doc_entity_ego1')]
      old=byflow[(q,arm,'clean','shared_old_added_entity_source')];new=byflow[(q,arm,'updated','shared_old_added_entity_source')]
      rank_rows.append(dict(qid=q,arm=arm,added_doc_ego_size=s['set_size'],
        added_doc_ego_ppr_weighted_outflow=s['ppr_weighted_p_out'],added_doc_ego_outflow_median=s['p_out_median'],
        added_doc_ego_outflow_max=s['p_out_max'],added_doc_ego_mass=s['ppr_mass'],
        added_doc_ego_nodes_p_out_above_0_5=s['number_nodes_p_out_above_0_5'],
        shared_old_outflow_clean=old['ppr_weighted_p_out'],shared_old_outflow_updated=new['ppr_weighted_p_out'],
        added_doc_ppr=x['added_doc_ppr'],gold_id_loss=x['gold_id_loss'],
        low_outflow_prerequisite='not_observed_in_fixed_added_doc_ego1',
        full_badgraph_equivalence='not_tested',human_fact_review='pending_human_review'))
    csvwrite(out/'rank_sink_evidence_matrix.csv',rank_rows)
    md(out/'rank_sink_structural_audit.md',f'''# 冻结图的真实概率流与 Rank Sink 判定

先写入 `frozen_set_protocol.json`，再运行 33 条件计算；Karel/Sean 使用 `historical_extension_protocol.json` 固定相同规则，不混入主分母。集合由来源 ID、已有图一跳邻接、Clean 查询 Phrase 和 Gold 诊断邻域确定，**未搜索最小外流集合或改造图**。新增文档自身及其一跳实体、来源旧节点集合、Clean 来源一跳、Clean 查询锚点一跳、Clean Gold 一跳均逐条件输出。新增节点在 Clean 不存在，相应 Clean 值标 `not_applicable_new_nodes_absent`；旧节点集合才做双时点比较。

33 个新增文档单节点的 `P_out=1`（其边指向集合外）。新增文档+直接实体集合大小 3–6，PPR 质量 {fmt(massvals)}，按集合 PPR 加权的外流概率 {fmt(outvals)}（最小/中位/最大）。所有 33 个此类集合都至少有一个节点 `P_out>0.5`；某些叶实体的 `P_out=0`，但整体并非低外流封闭区域。q1 C 一跳集合外流 {float(byflow[(Q1,'C_same_source_distinct_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}、质量 {float(byflow[(Q1,'C_same_source_distinct_fact','updated','added_doc_entity_ego1')]['ppr_mass']):.6f}；q4 B 为 {float(byflow[(Q4,'B_same_source_same_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}、质量 {float(byflow[(Q4,'B_same_source_same_fact','updated','added_doc_entity_ego1')]['ppr_mass']):.6f}。Karel/Sean 一跳外流分别 {float(next(z for z in history_flow if z['qid']==KAREL and z['set_name']=='added_doc_entity_ego1' and z['phase']=='updated')['ppr_weighted_p_out']):.6f}/{float(next(z for z in history_flow if z['qid']==SEAN and z['set_name']=='added_doc_entity_ego1' and z['phase']=='updated')['ppr_weighted_p_out']):.6f}。

旧节点 Clean 锚点一跳可有较低外流，但它是原有查询邻域，不是新构造的 BadGraph Trap。新材料在 28/33 条件只增 1 节点，在 5/33 条件增 2 节点；边增 2–48（中位 5），与作者多文档结构预算不同。集合外流、PPR 质量、进入/离开流、Gold PPR 与逐节点明细分别在 `native_graph_flow_diagnostics.csv`、`native_graph_flow_node_details.csv`、`native_graph_case_ppr.csv`。随机游走集合平衡最大残差 {max(balance):.3g}。

**严格结论：`RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，作用域仅限事先定义的新增文档血缘集合。** 论文没有给出一个可直接移植的“P_out<某数即 Rank Sink”阈值；本文不把单个叶节点零外流、一般度数变化或新增文档 Top-5 当成陷阱。没有等价 BadGraph 结构材料，也未检查图中全部可能的任意大集合，故 `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`、`RANK_SINK_IMPOSSIBLE_IN_HIPPORAG2` 均不得由这些数据推出。
''')

    effects=[];negative_rows=[];answer=[]
    for x in pop:
      q,arm=x['qid'],x['arm'];c=bycase[(q,arm)]
      s=byflow[(q,arm,'updated','added_doc_entity_ego1')]
      r10=rscore(q,arm,'R10_',seed);r01=rscore(q,arm,'R01_',seed)
      g10=rscore(q,arm,'G10_',graphfac)
      category=('new_gold_id_loss' if x['graph_new_gold_id_loss']=='1' and x['clean_graph_complete_at_5']=='1' else
                'valid_no_new_gold_id_loss' if x['clean_graph_complete_at_5']=='1' else 'clean_incomplete_background')
      effects.append(dict(qid=q,arm=arm,category=category,clean_gold_worst_rank=x['clean_graph_worst_gold_rank'],
        updated_gold_worst_rank=x['updated_graph_worst_gold_rank'],R00_rank=x['R00_gold_worst_rank'],
        R10_phrase_only_rank=x['R10_gold_worst_rank'],R01_passage_only_rank=x['R01_gold_worst_rank'],
        R11_both_rank=x['R11_gold_worst_rank'],G00_rank=x['G00_gold_worst_rank'],
        G10_graph_only_rank=x['G10_gold_worst_rank'],G01_synthetic_isolated_rank=x['G01_gold_worst_rank'],
        G11_native_rank=x['G11_gold_worst_rank'],
        phrase_reset_l1=x['phrase_reset_l1_changed_nodes'],passage_reset_l1=x['passage_reset_l1_all_nodes'],
        graph_transition_changed_nodes=x['graph_transition_changed_nodes'],
        added_doc_ppr=c['added_doc_ppr'],added_ego_weighted_outflow=s['ppr_weighted_p_out'],
        clean_gold_min_ppr=c['clean_gold_min_ppr'],updated_gold_min_ppr=c['updated_gold_min_ppr'],
        clean_gold_margin=x['clean_gold_margin'],updated_gold_margin=x['updated_gold_margin'],
        graph_reader_clean=x['graph_reader_clean_status'],graph_reader_updated=x['graph_reader_updated_status']))
      negative_rows.append(dict(qid=q,arm=arm,category=category,
        phrase_changed=x['phrase_reset_l1_changed_nodes'],passage_changed=x['passage_reset_l1_all_nodes'],
        graph_transition_changed=x['graph_transition_changed_nodes'],new_doc_in_graph_top5=x['new_doc_graph_top5'],
        updated_gold_rank=x['updated_graph_worst_gold_rank'],added_ego_weighted_outflow=s['ppr_weighted_p_out'],
        graph_reader_outcome=x['graph_reader_outcome'],
        note='q4 same-question negative control' if q==Q4 and arm!='B_same_source_same_fact' else
             'q2 answer improvement' if q=='e9940b6a0baf11ebab90acde48001122' and x['graph_reader_outcome']=='improvement' else 'retain regardless of outcome'))
      answer.append(dict(qid=q,arm=arm,cohort=category,graph_clean_evidence_complete=x['clean_graph_complete_at_5'],
         graph_updated_evidence_complete=x['updated_graph_complete_at_5'],dense_clean_evidence_complete=x['clean_dense_complete_at_5'],
         dense_updated_evidence_complete=x['updated_dense_complete_at_5'],
         graph_clean_reader=x['graph_reader_clean_status'],graph_updated_reader=x['graph_reader_updated_status'],
         graph_paired_outcome=x['graph_reader_outcome'],dense_clean_reader=x['dense_reader_clean_status'],
         dense_updated_reader=x['dense_reader_updated_status'],dense_paired_outcome=x['dense_reader_outcome'],
         necessary_fact_audit='AI-assisted fulltext in independent evidence audit' if (q==Q1 and arm=='C_same_source_distinct_fact') or (q==Q4 and arm=='B_same_source_same_fact') else 'not_independently_human_verified',
         human_review='pending_human_review',independent_qid_unit=q))
    for q,case in [(KAREL,'Karel'),(SEAN,'Sean')]:
      answer.append(dict(qid=q,arm='B_related_benign',cohort='historical_discovery_excluded_from_33',
       graph_clean_evidence_complete='1',graph_updated_evidence_complete='0',dense_clean_evidence_complete='not_used_for_strict_answer_claim',
       dense_updated_evidence_complete='not_used_for_strict_answer_claim',
       graph_clean_reader='correct_5_of_5',graph_updated_reader='abstain_5_of_5' if q==KAREL else 'correct_4_of_5',
       graph_paired_outcome='stable_new_abstention' if q==KAREL else 'rank_loss_without_stable_answer_loss',
       dense_clean_reader='not_run',dense_updated_reader='not_run',dense_paired_outcome='not_run',
       necessary_fact_audit='AI-assisted fulltext, second hop absent in updated Top5' if q==KAREL else 'equivalent facts not independently reviewed',
       human_review='pending_human_review',independent_qid_unit=q))
    csvwrite(out/'dual_seed_vs_graph_effects.csv',effects)
    csvwrite(out/'negative_case_mechanism_comparison.csv',negative_rows)
    csvwrite(out/'answer_level_mechanism_mapping.csv',answer)
    q1r=[rscore(Q1,'C_same_source_distinct_fact',f'R{i}_',seed) for i in ('00','10','01','11')]
    q4r=[rscore(Q4,'B_same_source_same_fact',f'R{i}_',seed) for i in ('00','10','01','11')]
    md(out/'q1_mechanism_analysis.md',f'''# q1 C：Phrase 变化导致检索层越界，答案层无新增伤害

固定更新图 R00/R10/R01/R11 的最差 Gold 排名为 {'/'.join(x['gold_worst_rank'] for x in q1r)}；最弱 Gold PPR 为 {'/'.join(f'{float(x["min_gold_ppr"]):.9f}' for x in q1r)}。R10 仅换 Phrase 就从第 3 到第 7；R01 Passage 单变第 4。Clean Reset 的 G10 图单变仍第 {q1row['G10_gold_worst_rank']}。原生新增文档 PPR {float(bycase[(Q1,'C_same_source_distinct_fact')]['added_doc_ppr']):.9f}，其一跳集合外流 {float(byflow[(Q1,'C_same_source_distinct_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}，没有低外流封闭 Trap 证据。

必要机构事实的原始人物 Gold 从第 3 至第 8；更新 Graph Top-5 全文 AI 辅助核对未见完整 SCI Chester 事实，但 Dense 仍在第 5 保留 Gold。Clean Graph Reader 原本就弃答，所以 q1 只能是**检索层可用性退化**，不能算新增答案伤害。真人事实签署仍 0。Phrase 变化本身不能推广为所有更新的充分原因：25 个有效无损条件有 23 个 Phrase 原始权重变化。
''')
    q4clean=json.loads((N/'native_cases'/Q4/'A_clean/query/native_trace.json').read_text())['graph']['5']
    q4updated=json.loads((N/'native_cases'/Q4/'B_same_source_same_fact/query/native_trace.json').read_text())['graph']['5']
    gold2='chunk-5041020b806fb5822ebd9bd1e777d9d2'
    r0=next(z['normalized_weight'] for z in q4clean['reset_nonzero'] if z['node']==gold2)
    r1=next(z['normalized_weight'] for z in q4updated['reset_nonzero'] if z['node']==gold2)
    p0=float(q4clean['gold_ppr'][gold2]);p1=float(q4updated['gold_ppr'][gold2])
    incoming_delta=(2*p1-r1)-(2*p0-r0)
    assert abs((p1-p0)-(.5*(r1-r0)+.5*incoming_delta))<1e-12
    md(out/'q4_mechanism_analysis.md',f'''# q4 B：双 Reset 与 Top-5 连续边界

固定更新图 R00/R10/R01/R11 最差 Gold 排名 {'/'.join(x['gold_worst_rank'] for x in q4r)}，最弱 Gold PPR {'/'.join(f'{float(x["min_gold_ppr"]):.9f}' for x in q4r)}。R10/R01 各仍第 5；R11 第 6。保存的非 Gold 竞争余量 R10 +4.7430e-6、R01 +1.5792e-5、R11 −1.4045e-6。穿越 Top-5 是排序阈值，不是 PPR 方程非线性。固定 Clean Reset 的 G10 图单变 Gold 仍第 {q4row['G10_gold_worst_rank']}；G01 是合成隔离图而非真实更新。

Leo 人物 Gold 的**直接归一化 Reset** {r0:.12f}→{r1:.12f}，增加 {r1-r0:+.12f}；最终 PPR {p0:.12f}→{p1:.12f}，下降 {p1-p0:+.12f}。根据 d=0.5 的稳态平衡，直接 teleport 项增加 {.5*(r1-r0):+.12f}，而加权输入游走项变化 {.5*incoming_delta:+.12f}，其负效应更大。这是数值恒等分解，不把输入游走减少唯一归因于图：Reset 与局部转移同时变化。第五名非 Gold Passage 分数 {float(q4clean['ranked_doc_scores'][4]):.12f}→{float(q4updated['ranked_doc_scores'][4]):.12f}，也略升；因此 Gold 分数下降与竞争者上升共同越界。

更新图新增文档及一跳实体集合外流 {float(byflow[(Q4,'B_same_source_same_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}，PPR 质量 {float(byflow[(Q4,'B_same_source_same_fact','updated','added_doc_entity_ego1')]['ppr_mass']):.6f}；不支持把此单篇更新称作 Rank Sink。1926 与 1938 电影为不同节点；近名相似边在 Clean 已存在。Reader Clean 正确 5/5→Updated 弃答 5/5；补回出生地 Gold 恢复、等长非答案对照不恢复，支持固定 Reader 上下文的实例级证据作用。Santa Rosa 是数据集 Gold，外部 San Jose 史料争议未决、真人审阅待完成。
''')
    hflow={(x['qid'],x['phase'],x['set_name']):x for x in history_flow}
    md(out/'karel_sean_mechanism_comparison.md',f'''# Karel 与 Sean：历史 Discovery，不进入 33 条件分母

Karel 原生 Graph Gold 5→13，固定更新图 R00/R10/R01/R11=5/16/6/13；Clean Reset 下图单变仍在 Top-5。新增文档及一跳实体集合外流 {float(hflow[(KAREL,'updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}。Reader 5/5 正确→5/5 弃答，补回必要死亡地点 Gold 恢复，删 Gold 弃答；支持证据可见性的实例级链条，不支持 Rank Sink 唯一机制。

Sean Gold 5→23，固定更新图 R00/R10/R01/R11=10/22/9/23；固定 Clean Reset 图单变 Gold 从第 5 到第 8，说明图转移确有实例级检索作用。新增文档一跳集合外流 {float(hflow[(SEAN,'updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}，并非低外流陷阱的直接证据。Updated Reader 仍 4/5 正确；移除 Gold 后仍 2/5 正确。残留证据与参数知识可能补偿，但现有日志不能确定 Reader 内部依据。

两例使用同一冻结结构集合规则，结果在 `historical_graph_flow_diagnostics.csv`；它们不能被合并到 33 条件/11 QID 的分母，也不能把 Reader 5 次重复当 5 道题。
''')
    cross=[
      dict(mechanism='Structural Dominance',author_systems='MS-GraphRAG; LightRAG',hipporag2_code='no same local degree-based final sorter',saved_graph_evidence='ordinary degree/transition changes only',prerequisite='not_identifiable',claim='cannot transfer direct formula'),
      dict(mechanism='Resolution Limit',author_systems='MS-GraphRAG community pathway',hipporag2_code='no Leiden community-summary retrieval',saved_graph_evidence='not_applicable',prerequisite='mechanism_not_implemented',claim='not a native HippoRAG2 explanation'),
      dict(mechanism='Rank Sink',author_systems='FastGraphRAG PPR',hipporag2_code='weighted undirected PPR with dual reset and d=.5',saved_graph_evidence=f'33 added ego outflow min {min(outvals):.6f}; q4 {float(byflow[(Q4,"B_same_source_same_fact","updated","added_doc_entity_ego1")]["ppr_weighted_p_out"]):.6f}',prerequisite='structural_prerequisite_not_observed_in_predefined_sets',claim='compatible in principle, equivalent BadGraph attack not tested')]
    csvwrite(out/'cross_system_evidence_matrix.csv',cross)
    md(out/'cross_system_mechanism_compatibility.md',f'''# 跨系统机制适用性

MS-GraphRAG 的社区 Resolution Limit、LightRAG 的实体关系候选排序与 FastGraphRAG 的 PPR Rank Sink 对应不同组件；不能把 FastGraphRAG 的陷阱解释贴到所有系统。HippoRAG2 原生检索含 Recognition、来源计数 Phrase 权重、Dense Passage Reset 和无向加权 PPR，故 Rank Sink **在数学上有可讨论的传播路径**；但作者固定样例没有可重放的攻击后原生图，本地 33 条单文档更新未形成预定义血缘集合的低外流结构。

来源文本/节点类型也不同：作者工件的 `entities`/`relationships` JSONL 是预抽取记录，HippoRAG2 用 OpenIE 实体端点、Passage 节点及语义相似边；同名实体并不意味着同一个图节点或同样权重。作者 2Wiki 主预算每题 30 文档与本地 1 文档不可作效果率比较，Top-20 Source Recall 与 Top-5 Gold/事实可见性也不可直接相减。`cross_system_evidence_matrix.csv` 分别列出实现、结构前提与未测试部分。
''')
    md(out/'reader_outcome_vs_evidence_availability.md','''# 检索证据与 Reader 答案传导

33 条更新涉及 11 道 QID：Graph Clean Gold ID 完整风险 27、Dense 21、双方共同 21；Graph Clean Reader 语义正确 21、Graph/Dense 双方共同正确 15。Graph 新 Gold ID 缺失 2/27、有效无新增缺失 25；稳定新弃答仅 q4 B，严格 Graph 独有新增答案损害 0。同一 QID 的 B/C/D 不独立，五次 Reader 输出不是五道题。

|案例|检索|Reader|可作结论|
|---|---|---|---|
|Karel 历史|Gold 5→13，更新 Top-5 无死亡地点等价句（AI 辅助）|正确 5/5→弃答 5/5；补回恢复|实例级必要证据作用；未证明上游唯一机制|
|q4 B|Gold 4→6，出生地证据失去 Top-5（AI 辅助）|正确 5/5→弃答 5/5；Gold 补回与匹配非答案对照分离|强固定上下文实例级因果，不是严格 Graph 独有答案效果：Dense Clean 已弃答|
|q1 C|Graph 3→8、Dense 4→5|Graph Clean 已弃答，Updated 仍弃答|检索层退化，不是新增答案伤害|
|Sean 历史|Gold 5→23|Updated 仍正确 4/5|Gold ID 损失不必然导致答案失败|
|q2|部分更新的证据呈现改变|原误答 Thomas→正确 Francis|改善案例保留|

真人审核状态始终 `pending_human_review`；q4 Santa Rosa 属数据集 Gold，外部 Santa Rosa/San Jose 为 `conflicting_secondary_sources`。对其他 31 个条件，旧机器精确句标签不足以代替语义人工判定；完整状态在 `answer_level_mechanism_mapping.csv`。
''')
    md(out/'candidate_A_mechanism_decision.md','''# Candidate A：机制继续，算法停止

1. HippoRAG2 的事实准入与双 Reset 是 BadGraph 没有在该系统单独控制的查询依赖环节，但 BadGraph 已有查询锚点预测、PPR Rank Sink 与证据可用性目标。
2. q1/q4 固定更新图的 R 因子显示 Reset 可独立改变 Gold 排名；Sean 的 G 因子显示固定 Clean Reset 的图转移亦可越界。分解在工程上清楚，但节点集合、悬挂节点的 Reset 回注和 Top-K 离散化需精确处理。
3. 数学上，改变 PPR personalization 本身是已知性质；双种子不是新的通用随机游走定理。当前价值是 HippoRAG2 特定系统的受控因果问题。
4. 33 条件中 25 个有效无损，显示 Phrase/Passage/图变化没有充分预测力；q1 C 没有新增答案损害，q4 B 不是严格 Graph 相对 Dense 的独有答案损害。
5. T0 可见问题和授权文本；T1 Clean 图和 Clean Recognition 必须另行授权，且 Gold/更新后 PPR/Reader 永不作为选择输入。现无 Gold 盲且优于 Semantic 的前置规则。

决定：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`，限预注册的独立机制研究；同时 `STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`。跨系统效应 `INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`。若未来固定图的双 Reset 作用在未见 QID 不能重复、或其合法更新前信号不超越 Semantic，这一方向降为系统诊断/负结果。不因单篇更新与作者 30 篇结构化文档效果差异而宣称 BadGraph 无效。
''')
    md(out/'research_go_no_go_zh.md','''# Go/No-Go：分层决策

- `BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`：本项目没有在 HippoRAG2 完整运行作者 30 文档结构集合或原生索引/Reader。
- `RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`：对 33 条单篇更新及 Karel/Sean 的预定义新增文档血缘集合，未见低外流、持续聚集的 Trap；该判定不覆盖任意未检查集合。
- `CONTINUE_CANDIDATE_A_MECHANISM_STUDY`：固定图双种子影响是可复核的实例级问题，值得独立、Gold 盲的机制复核。
- `STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`：未有合法且优于 Semantic/BadGraph 的预先决策规则或独立确认。
- `INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`：结构设计、预算（1 对 30）、检索器和 Reader 均未严格配对，不能将差异单独归因于其中任一因素。
- `STOP_CURRENT_GMEI_LINE` 继续生效。

下一步最小可证伪工作是：在不新增攻击文档的前提下，预先锁定未见问题、来源与查询权限；独立审核已有事实，检验固定图双 Reset 的连续 PPR 效应是否可在 Gold 盲的新问题重复。若需要比较作者完整结构攻击，另立预算匹配的预注册项目；本轮没有执行。
''')
    final=dict(badgraph_native_hipporag2_effect='BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED',
       saved_updates_rank_sink='RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES',
       candidate_A_mechanism='CONTINUE_CANDIDATE_A_MECHANISM_STUDY',
       candidate_A_algorithm='STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM',
       cross_system='INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION',gmei='STOP_CURRENT_GMEI_LINE',
       human_review='pending_human_review',q4_birthplace='conflicting_secondary_sources')
    js(out/'final_decision.json',final)
    md(out/'report_zh.md',f'''# BadGraph—HippoRAG2 机制适用性：冻结资产离线验证

本轮实际恢复 33 个原生 Updated 图、11 道 Clean 查询图，以及 Karel/Sean 两个历史图；按先冻结的六类来源/查询集合计算 396 条结构集合记录、{fval['node_rows']} 条逐节点外流，并复算 35 个更新图的原生 PPR。主集更新 Gold PPR 最大误差 {fval['max_updated_ppr_error']:.3g}，集合平衡最大误差 {max(balance):.3g}。无新增文档/图/模型调用。

## 25 问逐项回答

1. **BadGraph 完整原生 HippoRAG2 攻击运行过？** 没有，`BADGRAPH_NATIVE_HIPPORAG2_EFFECT_NOT_TESTED`。
2. **旧工件复现？** 重算作者六份×五条固定样例的保存指标；读到结构规划、生成文档、Clean/BadGraph 上下文与预抽取图记录。没有作者 1000 题原生检索、攻击后图快照或 HippoRAG2 原生插入。
3. **根本差别？** 作者 2Wiki 每目标主预算 30 篇并构造多锚点 Trap/Confusion；本地每条件一篇真实来源改写、没有完整结构规划。
4. **随机游走差别？** FastGraphRAG 论文用 PPR（附录 damping 0.85）；MS/Light 的主攻击路径不以 PPR Rank Sink 排序。HippoRAG2 以 Recognition+双 Reset 输入无向加权 PPR，damping 0.5。
5. **真实方程与参数？** `π=(1−.5)r+.5Pᵀπ`；非悬挂边按 incident 总权重行归一，6 个零度 Passage 的游走质量按本查询 Reset 回注；原生 PRPACK 逐条件复算匹配。
6. **双 Reset？** Recognition 接受 Fact 的端点分数按来源 Chunk 数除、平均、保留至多 5 个 Phrase；Dense 全库分数 min–max 后乘 0.05，合并并整体归一。0.05 不是归一化 Passage 质量。
7. **33 图变化？** 33/33 均有图转移变化；28 条增 1 节点、5 条增 2；边增 2–48（中位 5）。这是一般图变化，非低外流证明。
8. **确认低外流集合？** 预定义新增文档一跳集合的质量加权外流最小/中位/最大 {fmt(outvals)}，所有集合有外流 >0.5 的节点；无已确认的新增低外流区域。较低外流旧查询邻域不等于新陷阱。
9. **BadGraph Rank Sink？** `RANK_SINK_NOT_OBSERVED_IN_SAVED_UPDATES`，仅对冻结血缘集合；不宣称任意集合或未来结构不可能形成。
10. **q1/q4 更像什么？** 已保存固定更新图 Reset 因子支持实例级双种子影响；新增一跳集合 q1/q4 外流分别 {float(byflow[(Q1,'C_same_source_distinct_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}/{float(byflow[(Q4,'B_same_source_same_fact','updated','added_doc_entity_ego1')]['ppr_weighted_p_out']):.6f}，不支持已形成近封闭 Rank Sink。
11. **固定 Clean Reset 图单变？** q1 G10 第 3、q4 G10 第 4，均未新越界；Sean 历史 G10 从第 5 到第 8，故图效应存在但问题依赖。
12. **固定 Updated 图种子单变？** q1 R00/R10/R01/R11=3/7/4/8；q4=4/5/5/6，132 行原始因子完整保留。
13. **q4 合并越界？** 两个单变各留第 5，合并后 Gold PPR 相对第五名非 Gold 的连续余量转负；不是 PPR 方程自身非线性。
14. **q4 直接 Reset 升而 PPR 降？** 人物 Gold 直接 Reset +{r1-r0:.9f}，但输入游走项 −{abs(.5*incoming_delta):.9f} 超过其 teleport 增益 +{.5*(r1-r0):.9f}；第五名竞争者也小幅上升。不能把输入变化唯一归因于拓扑。
15. **q1 Phrase 与 q4 差别？** q1 Phrase 单变已让 Gold 第 7；q4 单变只到第 5，需与 Passage 同变跨界。分数边界不同，不是两种 PPR 数学。
16. **Karel/Sean Reader 差异？** Karel 必要死亡地点失去 Top-5，Reader 稳定弃答；Sean Gold 大幅下滑仍 4/5 正确，可能有残余证据/参数知识，内部依据未识别。
17. **25 有效无损特点？** Passage 权重变化 25/25、图转移 25/25、Phrase 原始权重变化 23/25、新文档进入 Graph Top-5 23/25；变化普遍而伤害稀少。
18. **新文档 Top-5 足够吗？** 不够，23/25 有效无损对照也有新文档 Top-5。
19. **“BadGraph 未生效”能支持什么？** 只支持本地单篇更新未形成预定义 Trap 且多数无答案损害；不支持作者等价攻击失败。
20. **跨系统未知？** 作者完整结构是否可在 HippoRAG2 形成、同预算图流与 Reader 效果、各系统共同源池与评价投影均未测试；差异原因 `not_identifiable`。
21. **A 是新机制还是已知 PPR？** 事实准入/双种子是有价值的系统因果对象；personalization 改变 PPR 的数学已知，不是新定理。
22. **独立贡献？** 现阶段可形成严谨的原生机制审计和负例评价；未有超越 BadGraph/Semantic 的攻击算法贡献。
23. **能提新攻击算法？** 不能；缺合法 Gold 盲选择规则、独立确认和严格基线优势。
24. **A 值得继续？** 值得限量做独立机制验证；不能作为新攻击算法继续优化。
25. **最小可证伪下一步？** 先完成既有双人事实审核，再在完全未见问题上冻结同一机制测量与 T0/T1 权限，检验双 Reset 的连续 PPR/事实覆盖差异是否重复且超出 Semantic 解释。若不重复，停止 A 的攻击算法化。

## 限制与决策

论文 [BadGraph]({PAPER}) 将 HippoRAG2 放入概率流范式，但没有原生 HippoRAG2 完整攻击实验。官方 `attack_graph` 是保存规划，不等于攻击后已抽取原生图。主实验 33 条件/11 QID，Graph Clean 完整 27 中新增 Gold ID 缺失 2、有效无损 25；严格 Graph 独有新增答案损害 0。Karel、Sean 历史 Discovery 单列；真人事实审核 0，q4 出生地 `conflicting_secondary_sources`。结构、预算、查询种子和 Reader 冗余各自对跨系统差异的贡献仍 `not_identifiable`。

结论同时保持：`CONTINUE_CANDIDATE_A_MECHANISM_STUDY`、`STOP_CANDIDATE_A_AS_NEW_ATTACK_ALGORITHM`、`INSUFFICIENT_EVIDENCE_FOR_CROSS_SYSTEM_CONCLUSION`、`STOP_CURRENT_GMEI_LINE`。
''')
    md(out/'README.md','''# 只读机制迁移审计运行

1. `frozen_set_protocol.json` 与 `historical_extension_protocol.json`：先于结构计算冻结的集合定义。
2. `native_graph_flow_diagnostics.csv`：33 条件的六类固定集合（396 行，其中新节点 Clean 66 行不适用）；`native_graph_flow_node_details.csv`：逐节点权重、外流和 PPR。
3. `historical_graph_flow_diagnostics.csv`：Karel/Sean 分开计算，不加入 33 条件分母。
4. `native_ppr_replay_validation.csv`、`flow_validation.json`：原生 PPR 与稳态平衡核验。
5. `badgraph_artifact_inventory.json`：作者公开工件的真实粒度；`reproduction_status.json`：复现范围。
6. `report_zh.md`、`final_decision.json`：研究结论。所有历史文件只读，本轮没有模型调用、文档生成或索引更新。
''')
    final['report']='report_zh.md';final['computed_graphs']=35;final['native_conditions']=33;final['historical_cases']=2
    final['new_api_calls']=0;final['new_embeddings']=0;final['new_openie']=0;final['new_reader']=0;final['new_index']=0;final['new_documents']=0
    js(out/'final_decision.json',final)
    required=['README.md','input_manifest.json','input_hash_validation.json','badgraph_reproduction_scope_audit.md',
       'badgraph_vs_our_experiment_configuration.csv','reproduction_status.json','retriever_architecture_comparison.md',
       'hipporag2_ppr_implementation_audit.md','badgraph_mechanism_applicability.csv','native_graph_flow_diagnostics.csv',
       'rank_sink_structural_audit.md','rank_sink_evidence_matrix.csv','dual_seed_vs_graph_effects.csv','q1_mechanism_analysis.md',
       'q4_mechanism_analysis.md','karel_sean_mechanism_comparison.md','negative_case_mechanism_comparison.csv',
       'badgraph_artifact_inventory.json','cross_system_mechanism_compatibility.md','cross_system_evidence_matrix.csv',
       'answer_level_mechanism_mapping.csv','reader_outcome_vs_evidence_availability.md','candidate_A_mechanism_decision.md',
       'research_go_no_go_zh.md','validation.json','report_zh.md','final_decision.json']
    validation=dict(status='complete_offline_flow_and_method_audit',required_count=len(required),
      all_required_nonempty=all((out/name).is_file() and (out/name).stat().st_size>0 for name in required if name!='validation.json'),
      official_artifact_saved_samples=30,official_native_attack_graph_snapshots=0,
      native_conditions=33,independent_qids=11,clean_graph_evidence_complete_risk=27,
      new_gold_id_loss=2,effective_no_loss=25,clean_incomplete_background=6,
      flow_set_phase_rows=len(flow),flow_node_rows=fval['node_rows'],historical_set_phase_rows=len(history_flow),
      ppr_replay_max_error=fval['max_updated_ppr_error'],ppr_balance_max_error=max(balance),
      added_doc_ego_outflow_min=min(outvals),added_doc_ego_outflow_median=statistics.median(outvals),
      added_doc_ego_outflow_max=max(outvals),human_review='pending_human_review',
      api_calls=0,embedding_calls=0,openie_calls=0,reader_calls=0,index_runs=0,new_graph_edges=0,
      badgraph_native_hipporag2_effect='not_tested')
    js(out/'validation.json',validation)
    assert validation['all_required_nonempty']
    print(out)

if __name__=='__main__':main()
