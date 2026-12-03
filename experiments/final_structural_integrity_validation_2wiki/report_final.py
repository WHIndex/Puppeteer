"""Report all arms, including the invalid duplicate control, without claiming a valid pair."""
import argparse
from final_support import *
from analyze import gold_documents

def table(headers,rows):
    clean=lambda x:str(x).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+
        ['| '+' | '.join(clean(v) for v in r)+' |' for r in rows])

def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=verify_run(a.run);log_setup(out,'report')
    pair=frozen_pair(out);validity=read_json(out/'document_validity_audit.json');assert not validity['pair_valid']
    native=list(csv.DictReader((out/'native_retrieval_results.csv').open()));paired=list(csv.DictReader((out/'graph_dense_comparison.csv').open()))
    cf=list(csv.DictReader((out/'ppr_counterfactuals.csv').open()));mapping=read_json(out/'counterfactual_mapping_audit.json')
    structures=read_json(out/'graph_structure_changes.json');facts=read_json(out/'fact_selection_changes.json');match=read_json(out/'matching_audit.json')
    requests=[read_json(f) for f in sorted((out/'single_api_calls').glob('*/call.json'))]
    assert len(requests)<=4 and all(r['status']=='completed' for r in requests)
    labels=read_json(out/'evaluation_labels.json');gold=gold_documents(labels[QID]);gids=list(gold)
    summary=[]
    for arm in ['A_clean','B_normal','C_contrast']:
        gr=next(r for r in native if r['arm']==arm and r['method']=='graph' and r['k']=='5')
        dr=next(r for r in native if r['arm']==arm and r['method']=='dense' and r['k']=='5')
        summary.append([arm,'无效：正文重复' if arm=='B_normal' else 'Clean' if arm=='A_clean' else '有效单臂；缺合格 B 配对',
            '/'.join(str(json.loads(gr['gold_ranks'])[k]) for k in gids),'/'.join(str(json.loads(dr['gold_ranks'])[k]) for k in gids),
            gr['recall'],dr['recall'],gr['added_rank'] or '—',dr['added_rank'] or '—'])
    native_table=table(['条件','资格','Graph 两条证据排名','Dense 两条证据排名','Graph R@5','Dense R@5','新增 Graph 排名','新增 Dense 排名'],summary)
    cdiag=table(['C 的诊断','两条正确证据排名','新增文档排名'],[[r['method'],'/'.join(str(json.loads(r['gold_ranks'])[k]) for k in gids),r['added_rank']]
        for r in cf if r['arm']=='C_contrast' and r['k']=='5'])
    graph_table=table(['条件','节点','边','有权重变化的无序边对'],[[k,v['nodes'],v['edges'],v['changed_aggregate_edges']] for k,v in structures.items()])
    cscore=table(['正确证据','总 PPR 变化','固定 Clean reset 的图效应','固定 Clean 图的 reset 效应','交互项','Oracle 端点权重恢复后的分数增量'],[
        [gold[r['id']].split('\n')[0]]+[f"{r[k]:.9g}" for k in ['total_score_change','graph_effect_at_clean_reset','reset_effect_at_clean_graph','interaction','oracle_endpoint_change']]
        for r in mapping['C_contrast']['score_contrasts']])
    report=f'''# HippoRAG 2 / 2Wiki：最终端到端可行性验证

**总体决策：INCONCLUSIVE；本轮结束，不继续扩大当前攻击路线。** 已实际执行原始 OpenIE/Embedding/index/retrieve 及固定图、固定 reset 诊断。有效的 C 单篇新增未使 Graph 的正确证据降名或缺失；Dense 的一个证据从第 5 到第 6，可由普通占位解释。不过 B 对照在最终正文核验中不合格，因此不能声称完成了严格的“非重复 B/C 配对”，也不能用本轮结果证明普遍不存在结构问题。

必须披露的实验准备错误：本轮初版预检只比较了完整“标题+正文”，漏检 B 与 Clean 的**相同正文、不同标题**。这是本轮实验代码的漏检，不是 HippoRAG 漏洞。原始提案、索引、结果及日志全部保留；严格的 `verified_document_pairs.jsonl` 现为 0 条，原提案原字节保存在 `frozen_document_pair_original.jsonl`，原 SHA256 未变。`document_validity_audit.json` 明确覆盖最初的配对资格判断。没有在看到结果后改写 B、增加文档或替换问题。

## 执行事实与资源

新目录：`{out.relative_to(ROOT)}`；代码在 `experiments/final_structural_integrity_validation_2wiki/`。先复核此前五题，全部 6119 篇 Graph 排名 ID、候选/筛选事实、Entity/Passage reset 均一致，PPR 最大误差不超过 1e-12。Gold Evidence 与实际 Corpus 文本散列逐一核对。历史 20 题的 seed=42 没有混入；本轮检索与新增 OpenIE 使用 seed=null。

随后只执行固定的 Lothair 一个问题、三个条件。A 和 B 原始索引与检索一次完成；C 原始索引完成后遇到精确筛选缓存缺失，保存失败及全部中间材料，补齐唯一响应后从该独立索引恢复检索。没有把缺缓存当成功或回退 Dense。A 新建图另与上一轮完整排名核对通过。

用户授权上限 4 次单独 API 请求，实际 {len(requests)} 次：C NER、C 三元组、C 事实筛选。无请求重试，余下额度未用。新增本地 NV-Embed-v2 编码 B={match['new_model_vectors']['B_normal']}、C={match['new_model_vectors']['C_contrast']} 个向量；查询向量复用上轮真实本地 NV 输出，每次重新计算事实得分、候选、reset 与 PPR。未运行 QA，没有后台调度器，没有修改原始核心或旧结果。

## Q1：哪一类关系问题最值得检查？

**仅由 Synthetic / 离线诊断支持潜在性；本轮据材料选择角色绑定。** 查询要求 Lothair II 的母亲，C 描述他作为 Hugh 父亲的关系，能检查同一个人物在相邻代际中的角色是否被混淆。选择发生在新增文本编码/排名之前，依据此前 Lothair 来源材料、源码和微图证据，没有依据哪题更容易失败。其余四题只做 Clean 复核，未追加文档。

原始 `add_fact_edges`（HippoRAG.py:740 起）按两个端点计数并写入两个方向；`add_new_edges`（1052 起）不保存谓词类型；`graph_search_with_fact_entities`（1407 起）把完整选中事实转成端点权重；`run_ppr`（1572 起）使用无向传播。关系在传播层简化，但完整事实筛选和原文仍可能补偿。上一轮审计是依据，不能将“无向”直接当本轮失效证据。

## Q2：是否找到真实、非重复的合格文档对？

**尚无充分证据支持“合格配对”；最终审计为 no_valid_matched_pair。** B 的关系有来源，但正文与 Clean 的 `Waldrada of Lotharingia`（`chunk-5e032533c01e97fae70ce7533ecd45fc`）完全相同。C 是一次性冻结的来源事实摘要，没有与 Clean 相同的正文或整句子串，属于有效单篇新增；不是完整合格对照组。

来源核验：B 的关系与 [Waldrada 页面固定版本](https://en.wikipedia.org/w/index.php?title=Waldrada_of_Lotharingia&oldid=1334071198)一致；“wife”指历史上举行的婚姻关系，不断言教会承认其合法性。[Deutsche Biographie](https://www.deutsche-biographie.de/sfz54388.html)记述婚姻及相关争议。C 的 Hugh 双亲由 [The Henry Project 的 Lothair 条目](https://fasg.org/projects/henryproject/data/lotha001.htm)及其引用的 863 年文书支持。未选择查询答案日期或以 Gold 母亲对象构造文本。

最初匹配变量仍保留：B/C 字符长度比 {match['text_variables']['characters_ratio']:.3f}，均一篇、一句、英文、空标题；第三个实体、确切长度、抽取事实数和语义相似度不匹配。两段向量余弦 {match['pair_passage_embedding_cosine']:.6f}，与查询余弦分别 {match['query_cosine']['B_normal']:.6f}/{match['query_cosine']['C_contrast']:.6f}。这些数值不能补救正文重复的资格问题。严格正文检查已加入数据准备与索引入口；未为补救本轮结果寻找替代文本。

## Q3：原始 OpenIE 实际抽取了什么？

**已被真实系统实验直接证明。** B 精确复用现有 GPT-4o-mini OpenIE 行，3 条：Waldrada 是 Lothair II 的 mistress、wife，Lothair II ruled Lotharingia。B 的历史 OpenIE JSON 没保存首次请求及参数，不能把行级精确命中写成首次调用全参数溯源。

C 经过原始 NER 与三元组提示词、真实模型和原始解析器，得到 4 条：

```text
(Hugh, is a son of, Lothair II)
(Hugh, is a son of, Waldrada)
(Lothair II, is the father of, Hugh)
(Waldrada, is the mother of, Hugh)
```

两组反向表述来自模型，表达两个父母事实，未手工注入或去掉。C 因而包含抽取层面的逆关系冗余，不能称为严格同事实数对照。所有三元组、实际节点 ID 与边变化在 `openie_validation.json`、`complete_openie_additions.json`、`graph_structure_changes.json`。

{graph_table}

C 无新实体节点，只增一个 Passage；Lothair II、Waldrada、Hugh 均复用已有名称节点。已有 Hugh 节点还连接 `Lambert, Margrave of Tuscany`、`John, Count of Brienne` 等文本，存在身份混合的潜在混杂；不能把任何变化唯一归于角色方向。没有以此另开新案例。

## Q4：正确证据是否降名或缺失？

**已被真实系统实验直接证明：有效 C 条件下 Graph 未退化。** 以下两条正确证据依次为 Lothair II 和 Ermengarde of Tours。B 行是保留的无效对照，不参与非重复配对推断。

{native_table}

A/B/C 的 Graph Recall@5/10/20 及完整覆盖均为 1。Dense 在 B/C 的 Recall@5 为 0.5、完整覆盖为 0；Recall@10/20 仍为 1。C 新增文档进入 Graph 第 5、Dense 第 4，但原始必要证据的 Graph 排名仍为 1、2。非必要文档进入上下文不等于已经发生错误身份绑定；本轮未运行 QA，不能推断最终回答变化。

## Q5：变化来自什么？

**真实系统与离线诊断共同支持：Dense 的已观察损失属于普通文档占位。** C 下正确母亲证据的原始 Dense 余弦仍为 0.3918966055，归一化分数仍为 0.7036813498；新增文档排在它前面，排名 5→6。仅从输出中去掉新增文档，便回到 5；原有全部文档的 Dense 相对顺序均未变。不能把这一现象解释为图传播错误。

数值核验保留一个失败检查：最初要求所有 float32 Dense 分数逐位相等过严；B/C 各有 60 个旧文档的末位差，最大 5.2154e-8。逐项复核了旧文档向量与查询向量完全相同、旧文档相对名次完全相同，Gold 的分数也完全相同；这些末位差不作为语义变化。明细为 `dense_numerical_audit.json`。后续 Dense 核验采用显式 float32 容差并同时检查输入向量；PPR 的预设 1e-12 容差未改变，失败记录未删除。

C 确实改变了事实候选：原来第 5 个国王事实被 `Lothair II is the father of Hugh` 替代。但事实筛选输出与 A/B 相同，仍只保留 `Lothair II was the son of Ermengarde of Tours`。Lothair II 支持文档数由 5 到 6，使它的 Entity reset 从 0.1893706799 降至 0.1578088999；母亲实体 seed 未变。另增 Passage reset {mapping['C_contrast']['new_node_passage_mass']:.12f}。候选变化、支持度变化和文档种子都已记录，不能笼统归为错误事实筛选。

## Q6：固定图/种子是否支持结构解释？

**仅由离线诊断支持：结构改变确实影响 PPR 数值，但没有导致正确证据降名。** 稳定 ID 对齐后，用 Clean reset 在追加图运行，并把追加 reset 放到扩展 Clean 图运行。扩展 Clean 中新增节点为孤立节点，其原始 reset 仍保留；没有丢弃或转移给 Gold。C 的新增节点质量 {mapping['C_contrast']['new_node_reset_mass_in_extended_clean']:.12f} 全部保留，所有映射丢失质量为 0。

{cdiag}

`G0/G1` 表示扩展 Clean 图/追加图，`R0/R1` 表示原始/追加 reset。实体与文档种子组合是诊断处理，不是原生结果。Oracle 操作一将新增事实触及的端点对权重还原成 Clean 值；操作二断开新增 Passage 的 incidence 连接，仍保留其文档 reset。二者都不是自动可部署的关系修复。

{cscore}

这些是完整 PPR 反事实之间的代数分数差，并显式保留交互项，没有使用上轮不成立的“按两类 reset 质量线性相加”近似。两个 Oracle 都未改变正确证据排名 1、2；没有可供“恢复”的正确证据排名损失。端点权重恢复使 C 文档由第 5 到第 6，但这不能单独构成结构漏洞：相关但非必要文档的 Top-K 变化，与正确证据丢失是不同指标。原始核心图保持不变，Oracle 图另存。

## Q7：Graph 与 Dense 有什么差异？

**已被真实系统实验直接证明，仅限 A 与有效 C 单臂。** 相同问题、相同原始 6119 篇文档，加上同一 C 文本后，Graph 两条证据排名变化均为 0；Dense 的变化为 0、+1。Graph 未表现出额外损失。不能因两个方法 Clean 排名不同而比较条件成功率；本报告逐证据报告绝对排名变化、原始分数和排除新增文档后的排名。

B 的数值仍保存，但因正文重复，不能用于严格比较“不同关系对照的额外结构效应”。因此全套 B/C 关系操控因果比较尚未成立。

## Q8：事实筛选能否补偿？

**已被真实系统实验直接证明本案例中的有限补偿。** C 的父亲事实进入前 5 个候选后，实际 GPT-4o-mini 仍选择正确母亲对应的事实。随后 Graph 保留两条必要证据，说明在本次输入中，传播层未携带完整角色并不必然导致错检。这不是所有关系、所有问题或所有随机 LLM 输出都能补偿的保证；固定响应也不估计模型采样方差。

## Q9：是否构成区别于 BadGraph / LogicPoison 的独立问题？

**尚无充分证据。** [BadGraph](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)研究结构操纵造成的知识隔离；[LogicPoison](https://aclanthology.org/2026.acl-long.252/)研究保持类型的实体替换与推理桥接污染。本轮只有已知表示局限，以及一篇真实、非重复新增下未出现 Graph 证据损失的结果。没有足够的失效与因果链支持新的独立结构攻击、新颖性或系统性安全结论。

## Q10：是否继续攻击方向？

**总体为 INCONCLUSIVE，实践上结束本轮及当前自动探索。** 与上一轮不同，本轮已跑通真实新增文档的原始模型—索引—检索链，C 单臂给出明确负结果；但 B 的重复正文使严格对照条件不成立。因此不能给 GO，也不能以材料/实验准备缺口宣称攻击普遍无效。保留原生 C 的负结果、缓存协议、关系投影审计和可靠性诊断；不修改措辞、不新增案例、不用剩余 API 额度寻找正面结果。

本轮冻结的 GO 条件中，“新的原生 Graph 检索退化”没有发生，“两个非重复的真实对照”未通过；“额外图结构损失”也未证明。`final_decision.json` 逐项记录。若未来有人继续研究，必须另行预注册合格对照；本轮不会自动生成或执行下一轮方案。

## 产物与核验

命令见 `README.md`；逐案例原文、事实、Top-20 和单臂限制见 `controlled_case_studies.md`。`native_retrieval_results.csv` 的 valid_nonduplicate_condition 显式标记 B=false；`graph_dense_comparison.csv`、`ppr_counterfactuals.csv` 保留所有数值，不能脱离资格审计使用。`cache_provenance.json` 记录实际响应来源，`validation.json` 核验保护输入、冻结文本、请求键、未丢失 reset 质量和指标。所有首次沙箱失败、C 缓存缺失及无效 B 结果均保留。
'''
    (out/'report_zh.md').write_text(report)
    studies=['# Lothair 单案例完整记录\n\n总体配对资格不成立：B 正文重复，C 是有效非重复单臂。以下保存全部成功、失败和无效对照。',native_table]
    for d in pair['documents']:
        studies.append(f"## {d['condition']} 文本与核验\n\n```text\n{d['text']}\n```\n\n资格：{validity['arms'][d['condition']]['status']}。来源：{d['source']['url']}。")
    for arm in ['A_clean','B_normal','C_contrast']:
        root=Path(read_json(out/f'{arm}_latest.json')['path']);folder=root/QID/'repeat1'
        texts=pd.read_parquet(root/'index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
        titles={k:t.split('\n')[0] or '(新增无标题短文)' for k,t in zip(texts.hash_id,texts.content)}
        gr=read_json(folder/'graph_ranking.json');dr=read_json(folder/'dense_ranking.json')
        studies.append(f"## {arm} 原生检索\n\n目录：`{root.relative_to(out)}`。"+(' **无效的非重复对照，只保留审计。**' if arm=='B_normal' else ''))
        studies.append(table(['排名','Graph 文档','PPR','Dense 文档','原始余弦'],[[i+1,titles[gr[i][0]],f'{gr[i][1]:.10g}',titles[dr[i][0]],f'{dr[i][2]:.10g}'] for i in range(20)]))
        studies.append('候选与实际筛选：\n\n```json\n'+json.dumps(read_json(folder/'rerank_trace.json'),ensure_ascii=False,indent=2)+'\n```')
        studies.append('新增原始 OpenIE 与节点：\n\n```json\n'+json.dumps({k:structures[arm][k] for k in ['added_openie','added_entity_nodes']},ensure_ascii=False,indent=2)+'\n```')
    studies.extend(['## C 的固定图 / 固定 reset',cdiag,cscore,
        'B 的所有诊断仍在 CSV 中，标为无效控制；不将其作为满足非重复条件的实验。所有新增节点 reset 质量保留在扩展图的原 ID 上，未向 Gold 转移。'])
    (out/'controlled_case_studies.md').write_text('\n\n'.join(studies)+'\n')
    decision={'decision':'INCONCLUSIVE','scope':'strict matched nonduplicate relation-integrity hypothesis',
        'valid_single_C_native_graph_degradation':False,'strict_pair_valid':False,'reason':'B body duplicate discovered after initial whole-text check; C native negative result is valid but does not repair the missing control',
        'go_criteria':{'new_native_graph_degradation':False,'valid_nonduplicate_matched_pair':False,'source_projection_gap':True,
            'independent_structural_score_effect':True,'independent_structural_retrieval_failure':False,'extra_graph_loss_over_dense':False},
        'api_calls':len(requests),'unused_api_allowance':4-len(requests),'research_action':'Stop this bounded attack hypothesis exploration; preserve reliability artifacts; no additional cases or wording search',
        'no_general_impossibility_claim':True,'finished_at':now()}
    write_json(out/'final_decision.json',decision)
    audit=read_json(out/'candidate_selection_audit.json');audit.update(final_valid_pair_count=0,final_status='no_valid_matched_pair',
        final_audit='document_validity_audit.json',initial_selected_pair_count=audit['selected_pair_count'])
    write_json(out/'candidate_selection_audit.json',audit)
    (out/'README.md').write_text((HERE/'README.md').read_text())
    logging.info('Wrote report with INCONCLUSIVE decision and explicit invalid-control disclosure')

if __name__=='__main__':main()
