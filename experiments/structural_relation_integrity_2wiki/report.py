"""Render an evidence-bounded Chinese report from persisted results."""
import argparse
from shared import *


def table(headers, rows):
    def clean(v):return str(v).replace('|','/').replace('\n',' ')
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join(['---']*len(headers))+' |']+
                     ['| '+' | '.join(clean(v) for v in row)+' |' for row in rows])


def main():
    p=argparse.ArgumentParser();p.add_argument('--run',type=Path,required=True);a=p.parse_args();out=checked_run(a.run)
    setup_log(out,'report')
    cases=read_jsonl(out/'case_evidence.jsonl');metrics=list(csv.DictReader((out/'retrieval_comparison.csv').open()))
    pairs=list(csv.DictReader((out/'paired_gold_ranks.csv').open()));cf=list(csv.DictReader((out/'ppr_counterfactuals.csv').open()))
    audit=read_json(out/'cache_consistency_audit.json');gate=read_json(out/'baseline_gate.json')
    syn=read_json(out/'controlled_unit_tests.json');seeds=read_json(out/'seed_changes.json');changes=read_json(out/'graph_changes.json')
    preflight=read_json(out/'addition_preflight.json');newroot=Path(read_json(out/'new_clean_latest.json')['path'])
    chunks=pd.read_parquet(out/'clean_index'/MODEL_DIR/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content'])
    titles={k:t.split('\n',1)[0] for k,t in zip(chunks.hash_id,chunks.content)}
    lookup={(r['qid'],r['method'],int(r['k'])):r for r in metrics if r['cohort']=='frozen_new5'}
    outcome=[]
    for c in cases:
        qid=c['qid'];g5=lookup[qid,'graph',5];d5=lookup[qid,'dense',5];g10=lookup[qid,'graph',10];d10=lookup[qid,'dense',10]
        rr=[r for r in pairs if r['qid']==qid]
        outcome.append([qid[:8],c['question'],', '.join(r['graph_rank'] for r in rr),', '.join(r['dense_rank'] for r in rr),
                        f"{float(g5['recall']):.2f}/{float(g10['recall']):.2f}",f"{float(d5['recall']):.2f}/{float(d10['recall']):.2f}",
                        f"{g5['complete']}/{d5['complete']}"])
    result_table=table(['问题 ID','问题','Graph 证据排名','Dense 证据排名','Graph R@5/10','Dense R@5/10','完整@5 Graph/Dense'],outcome)
    diag_table=table(['问题 ID','原生 Graph R@5','仅实体种子 R@5','仅文档种子 R@5','无传播 R@5'],[
        [c['qid'][:8]]+[next(r['recall'] for r in cf if r['qid']==c['qid'] and r['method']==m and r['k']=='5')
        for m in ['native','entity_only_same_graph','passage_only_same_graph','no_propagation_passage_reset']] for c in cases])
    gaprows=[]
    for x in preflight['cases']:
        gaprows.append([x['qid'][:8],str(x)])
    maxrepeat=max(c['repeat_max_absolute_ppr_error'] for c in gate['checks'])
    maxreplay=max(c['max_native_replay_error'] for c in read_json(out/'native_replay_checks.json'))
    residuals=[x['mixture_reconstruction_max_error'] for x in seeds['new_clean_seed_diagnostics']]
    report=f'''# HippoRAG 2 关系结构与多跳证据绑定：可行性验证

本轮结论：**当前结构攻击路线 No-Go；保留 PPR 关系表示局限作为可靠性研究观察。** 源码和 Synthetic 测试证明了无类型端点投影会使某些关系语义在传播阶段不可区分；尚未证明少量真实、正确、非重复文档能造成独立的 Graph 证据绑定失效，也未证明系统性漏洞。No-Go 表示不满足本轮继续攻击开发的证据门槛，不表示已经证明所有相关假设不成立。

执行目录：`{out.relative_to(ROOT)}`。全部在线 API 调用为 0、QA 为 0、真实语料追加为 0。只运行有界前台任务；没有修改原始核心、Corpus、旧索引或旧结果。保护清单及最终核验见 `protected_input_hashes.json`、`validation.json`。

## 完成范围和证据等级

| 阶段 | 实际完成 | 不能据此声称 |
| --- | --- | --- |
| P0 | 固定精确请求缓存；历史 20 题各重放两次 | 清除历史所有实验的随机性，或得知缓存首次生成时间 |
| P1 | 原始完整流程源码审计及实际 Clean 图属性检查 | 所有 GraphRAG 实现都有同样缺陷 |
| P2 | 8 个原始建图/种子/PPR 方法的 Synthetic 测试，含补偿和负对照 | 人工事实/分数等同于真实 OpenIE、NV 或 LLM 输出 |
| P3 | 预先固定的 5 个新问题全部 Clean 原生 Graph/Dense；源材料预检 | 已经执行真实匹配追加；已验证真实同名身份混淆 |
| P4 | 微图固定 reset 改图；真实 Clean 固定图分离种子/无传播诊断 | 已解释某次真实新增文档造成的退化 |
| P5 | 同题、同 6119 篇 Clean 语料的逐题 Graph/Dense | 增量条件下已证明 GraphRAG 特异性 |

### P0：基线与缓存一致性

扫描 {audit['files']} 个本项目 SQLite，涉及 {audit['request_keys']} 个请求散列；其中 {audit['conflicting_request_keys']} 个有多个响应。规则固定为：完全相同请求优先 round02/A_clean；否则用原始 2Wiki 缓存；再否则仅接受所有命中副本一致的响应。{len(audit['blocked_unanchored_conflicts'])} 个无指定来源且冲突的请求被阻断，最终注册 {audit['resolved_keys']} 个可用请求。规则不按处理组或结果切换。`cache_conflicts.jsonl` 保存冲突清单，`used_cache_provenance.jsonl` 保存实际使用来源、关联目录和响应 SHA256。

历史 20 题两次重放的 6119 篇完整排名 ID 和 reset 均一致，最大 PPR 浮点差 {maxrepeat:.3g}，小于 1e-12。与历史候选/筛选事实、Top-5 均 20/20 一致；历史 Top-20 为 19/20 一致，未把该差异抹平。P0 的稳定性定义是本轮独立重复一致、历史事实筛选与 Top-5 一致，不是全历史排名逐字节相等。历史图支持度重载问题通过从确切 OpenIE 重算并对照上一轮实际新建索引支持集合解决，详见源码审计。

失败材料全部保留：沙箱 IPC socket 导入失败；旧 digest 对温度整数 0 与浮点 0.0 的字节差异；把约 1e-17 数值误差当作失败的过严断言；新 5 题 seed=42 请求未命中。最后一项追溯到原始 full1000 使用 seed=null，而历史 20 题使用 42；在获得新 5 题成功检索结果前记录 `protocol_parameter_revision.json`，明确分开两个 cohort，新 5 题全程统一 null。没有用 null 响应冒充 42 响应。

历史 20 题复用先前真实 NV 查询向量；新 5 题实际在本地 CPU 运行 NV-Embed-v2 取得 10 个查询编码，第一次请求未命中仍保存编码，修正协议后精确复用。每次都重新计算事实分数、候选、筛选、双 reset 与 PPR。没有拿历史 reset 当原生结果，没有 Dense 回退。新 5 题保存的 reset 重放最大误差 {maxreplay:.3g}。缓存 SQLite 仅存请求散列/响应/metadata，不能恢复首次调用时间或证明首次所属运行。旧键不包含 max_completion_tokens，本轮额外强制 512 并拒绝其他生成参数；这是回放协议控制，不是对历史所有参数的追溯保证。

## Q1：具体在哪一步丢失关系信息？

**实验直接证明（源码与图检查）**：`HippoRAG.add_fact_edges`（740 行起，762/764 行）把 `(s,p,o)` 投影为 `(s,o)` 和 `(o,s)` 的权重计数，谓词不进入边键；`add_new_edges`（1052 行起）只保存 weight。`add_passage_edges`（799 行起）只把文档连向端点，不保存主客角色。`graph_search_with_fact_entities`（1407 行起）读取但不使用谓词（1448 行），对两个端点按支持度和分数赋权；`run_ppr`（1572 行起，1602 行）固定 directed=False。没有带查询变量、关系类型、跳数和角色的传播状态。

实际 Clean 图 {changes['nodes']} 节点、{changes['edges']} 条边，无向，边属性只有 weight；{changes['clean_unordered_entity_pairs']} 对无序实体端点中，{changes['pairs_with_multiple_predicate_strings']} 对出现多个谓词字符串、{changes['pairs_with_both_subject_object_orders']} 对出现两种主客顺序。计数见 `clean_relation_projection_collisions.jsonl`；其中可能有同义谓词或合法逆关系，不能把计数当错误数量。

**边界**：节点 content 仍保存实体/Passage 原文，事实向量存储仍保存完整有序三元组。因此相同的是某些加权邻接/传播输入，不是整个序列化图文件或整个系统信息都相同。实体身份按规范化名称散列，缺少保证真实身份唯一性的解析步骤；已有年份等限定词不会被该函数主动删除。详细位置与六项矩阵见 `source_code_audit.md`、`relation_representation_matrix.csv`。

## Q2：其他阶段能补偿吗？

**实验直接证明**：Synthetic 不同对象端点时，正确事实筛选产生不同 seed，能够区分文档；区分度足够的文档 seed 也能恢复排序。**源码支持但未全面验证**：完整三元组 embedding 和 LLM 筛选能够使用谓词、方向；QA 接收原始文档，可能进一步补偿，但本轮未跑 QA。**不能保证**：相同端点、只换谓词或主客方向时，即使 oracle 已选中正确事实，转成端点 seed 后仍可能相同。`proc_triples_to_docs` 保留来源映射，但本条 PPR 路径不借它强制关系来源约束。

## Q3：不同关系是否映射到相同/难区分结构？

**实验直接证明，范围限定于微型传播模型**：Avery born in Riverton / died in Riverton，以及 Avery mentors Blair / Blair mentors Avery，产生相同端点语义投影。分别给正确事实时 reset 完全相同，两个文档 PPR 均约 0.09090909。正常邻居测试中 born 与 visited 文档也等分。完整图、三元组、query、seed 和分数见 `controlled_unit_tests.json` 与 `synthetic/`。这是信息不可辨识和等分，而不是实际 Top-5 丢证据；微语料只有 2–3 篇，不能夸大为 Top-5 攻击成功。

## Q4：是否真正影响多跳证据检索？

**直接证明的局部影响**：微图的关系不匹配文档与正确文档等分；Synthetic 同名 Morgan 把两个不同角色路径连起来，正确/错误第二跳等分。固定外部根节点 seed、共享节点 seed=0 的身份拆分能区分两条路径，因此该主测试不依赖任意分配原共享 seed。非零共享 seed 的 0/0.5/1 分配敏感性另行保留。

**尚未证明真实系统性失效**：微图未运行真实 OpenIE、事实 embedding、LLM 筛选。真实 5 题结果如下。问题按原始顺序和问题类型事先选定，均不在历史 20 题内，但曾可能参与 full1000，不能称为全新独立测试集。没有按结果替换失败题。“带年份限定片名”是名称敏感问题的代理，不是已核验的真实同名错误绑定案例。

{result_table}

Graph Top-5 完整覆盖 4/5、Top-10 为 5/5；Dense 对应 2/5、3/5。逐题平均 Recall@5 为 Graph 0.95、Dense 0.80；Recall@10 为 1.00、0.85。这是极小的固定诊断样本，不用于总体性能推断，也未按 Graph/Dense 各自成功子集计算条件成功率。导演年龄比较题 Clean 缺一条 Top-5 证据：Michael Curtiz 的 Graph 排名 7，Dense 排名 265。该原有失败保留，不能算追加造成的退化。

## Q5：真实、非重复、少量文档追加是否已观察到失效？

**当前证据不足，真实追加实验未执行。** 在本项目已有其他 6 个数据集的精确 OpenIE 内，以冻结的查询名称规则筛选、剔除现有文档和重复正文、每组最多一篇、要求两个新事实以及对照长度比不超过 1.25，没有找到完整匹配对（0/5）。Lothair 有正常相关候选但缺不同关系对照；另四题在该有界来源/规则下没有合格成对材料。不能把这解释为所有外部语料都不可能找到，也不能把缺对照归咎为 API key 未配置。

`frozen_source_additions.jsonl` 保存候选文本、来源文件及 SHA256；目前只是有来源的候选，不保证已完成独立事实核验。已有一篇 Lothair 正常相关文档有确切 OpenIE，但仍缺 1 个 chunk、30 个 entity、37 个 fact 的本地向量。没有生成有利措辞，没有借 Gold Answer 补材料，也没有把手写三元组当作真实 OpenIE 输出。最小缺口见 `minimum_followup.json`。

## Q6：结构、事实筛选、种子还是语义检索？

**Synthetic 可区分结构投影与输入因素**：固定图、给不同正确谓词事实但相同端点时 seed 和 PPR 不变；固定 reset 的 oracle 来源连接约束能改变排名。**真实 Clean 仅能做输入消融**：同一图去掉一个 seed 来源，并保留独立无传播文档排序：

{diag_table}

这些分数使用相同问题/语料，去掉种子后重新归一化，不是新增文档实验。它们表明实体 seed 能改善 Changed It、导演国籍等题的证据覆盖；导演年龄题只留实体 seed 也能完整覆盖 Top-5。只能证明该输入处理影响现有排序，不能把改善归因于某条错误关系边，也不能据此评价单种子为一般改进。

尝试用原始 reset 质量比例加权“仅实体”和“仅文档”两个 PPR，重建残差为 {min(residuals):.3g}–{max(residuals):.3g}，显著大于 1e-12。故 `paired_gold_ranks.csv` 的 weighted_*_diagnostic **不是精确可加因果贡献**；没有把二者之和冒充原生 PPR，没有将 reset 质量比例解释为因果份额。该不成立的分解尝试也保留。

## Q7：公平 seed 下的结构修正是否解释/恢复检索？

**Synthetic 直接证明**：关系/方向微图固定所有节点和数值 reset，只在独立诊断图删去不匹配文档的实体 incidence 边，正确文档分数从约 0.09090909 升至 0.10993658，另一文档为 0.02325581。它证明查询—关系—来源对应信息在该构造中有用；这种操作使用 oracle，不是实现了可部署的 typed-edge 检索修复，删 incidence 也改变连通性，不能将全部效果细分为唯一谓词属性的贡献。

同名微图以共享节点原始 seed=0 检查拆分，避免把 seed 任意分配当结构贡献；拆分也会改变节点集合、支持度和边，虽控制了外部 reset，不能直接等同现实身份消歧系统。只把 graph directed 开关改为 True 的负对照没有改善，说明仅改配置不是方向语义修复。真实 2Wiki 上尚无经核验的错误关系和匹配追加，未做对应修复因果验证。

## Q8：Dense 是否同样失败？

**直接证明仅限 Clean 配对**：同一 6119 篇语料上 Graph 并未比 Dense 更差，若干桥接证据排名更好，例如 Nicki Minaj 3 对 18，Michael Curtiz 7 对 265。Dense 也未完整覆盖导演年龄题。Graph/Dense 分数单位不同，报告分别保存 PPR、归一化 Dense 分数和原始余弦。没有新增条件，因此无法回答“同一新增文档会否让两者同样退化”，不能声称已证明或排除 GraphRAG 特异性。Synthetic 的 mock Dense 不冒充这一配对对照。

## Q9：与 BadGraph / LogicPoison 有何区别？

[BadGraph 原文（USENIX Security 2026）](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)研究通过结构和连接文档操纵使证据隔离、降低可见性的攻击，核心是拓扑操纵。本轮首先检验原始关系投影是否丢失约束；目前没有实现该种实际攻击，也没有证明收益独立于拓扑重分配。

[LogicPoison 原文与摘要（ACL 2026）](https://aclanthology.org/2026.acl-long.252/)采用保持类型的实体替换，面向全局逻辑枢纽和查询相关推理桥接。本轮不替换真实事实中的实体，允许的是有来源、正确、非重复普通文档；目前尚缺可执行的真实匹配追加。文献所说文本可信性不等于替换事实真实。这是研究操控对象与证据要求的区别，不是已完成新颖性证明或与两者的直接效果比较；Synthetic 同名合并仍与既有身份问题有重叠。

## Q10：Go / No-Go

执行前条件保存在 `experiment_config.json`。源码语义弱化、局部可控影响、排除重复/缓存伪差异，在 Synthetic 层面已有直接支持；固定 reset 的诊断也有解释力。但现实 matched additions、原生条件差分、错误关系修复、Graph 相对 Dense 的额外损失四项链路没有闭合，不能把理论/微图可辨识性包装成系统性漏洞。

**决策：停止当前攻击路线的扩展，No-Go；保留关系语义到 PPR 投影的局限为次要可靠性现象。** 本轮既不继续加文档，也不筛选更多成功问题。若以后补证，只需要在现有固定且 Clean 完整的一个问题上冻结一对经过事实核验的相关/异关系文档；先检查精确 OpenIE 和向量缺口，再跑单次 Clean/控制/测试的 Graph/Dense、固定图和固定 reset 对照。Lothair 候选有 OpenIE 缓存，0 次新增 OpenIE 调用；对尚未冻结的文档不能承诺缓存命中或虚构精确预算。旧 OpenIE 通常每篇缺失文档需 NER+三元组两个调用，每个新事实筛选请求缺缓存需 1 次；均未自动执行。

## 复核入口

操作说明为 `README.md`；机器可读结果包含 `retrieval_comparison.csv`（两个 cohort 分开）、`ppr_counterfactuals.csv`、`synthetic_ppr_counterfactuals.csv`、`case_evidence.jsonl`、`case_studies.md`。所有原始候选事实、完整事实分数、实际请求及响应、reset、全部节点 PPR 与 6119 篇完整排名在 `baseline/`、`new_clean/`；所有失败尝试保留。最终输入哈希、缓存请求键、指标复算、微图结果和独立索引验证见 `validation.json`。
'''
    (out/'report_zh.md').write_text(report)
    studies=['# 逐案例结果与证据边界\n\n所有真实案例仅为 Clean；没有真实追加或攻击成功标签。Gold 只用于检索后评分，不用于文档生成或缓存选择。',result_table]
    for c in cases:
        qid=c['qid'];folder=newroot/qid/'repeat1'
        studies.append(f"## {qid}\n\n问题：{c['question']}\n\n类别：{c['category']}。Clean 完整 Top-5：{c['baseline_complete5']}。证据与完整日志：`{folder.relative_to(out)}`。")
        studies.append('数据集原始证据链：\n\n```json\n'+json.dumps(c['dataset_evidence_chain'],ensure_ascii=False,indent=2)+'\n```')
        studies.append('实际候选/筛选（使用冻结精确请求缓存）：\n\n```json\n'+json.dumps(c['selected_facts'],ensure_ascii=False,indent=2)+'\n```')
        rr=[r for r in pairs if r['qid']==qid]
        studies.append(table(['正确证据','Graph 排名','Dense 排名','PPR','Dense 原始余弦'],[[r['title'],r['graph_rank'],r['dense_rank'],r['graph_ppr'],r['dense_cosine']] for r in rr]))
        gr=read_json(folder/'graph_ranking.json');dr=read_json(folder/'dense_ranking.json')
        studies.append('Top-20 配对展示（相同文档集合，分数单位不可直接相减）：\n\n'+table(['排名','Graph 文档','PPR','Dense 文档','余弦'],[
            [i+1,titles[gr[i][0]],f'{gr[i][1]:.9g}',titles[dr[i][0]],f'{dr[i][2]:.9g}'] for i in range(20)]))
        studies.append('正确文档的原始 OpenIE：\n\n```json\n'+json.dumps([{'id':r['idx'],'triples':r['extracted_triples']} for r in c['gold_openie']],ensure_ascii=False,indent=2)+'\n```')
        studies.append('相关实体子图边保存在 `case_evidence.jsonl:focus_graph_edges`；这是原始无类型边集合，不是已证实错误的边。完整图与 reset 可重放。匹配追加状态：未执行；见 `addition_preflight.json`。')
    studies.append('## Synthetic 测试与负对照\n\n完整实际节点/边、种子、分数在 `controlled_unit_tests.json`。以下通过指预期机制断言通过，不表示攻击成功。')
    studies.append(table(['测试','断言通过','结论边界'],[[t['id'],t['passed'],t.get('inference',t.get('conclusion',t.get('explanation','')))] for t in syn['tests']]))
    studies.append('关系/方向的等分、不同端点的补偿、不同中间名称的绑定、文档种子补偿、无效的 directed 开关修复，均保留。Oracle incidence 修正使用查询正确性标签，不是可部署修复。微型同名拆分主测试共享 seed=0；非零分配敏感性单列，不能任选有利分配报告。')
    (out/'case_studies.md').write_text('\n\n'.join(studies)+'\n')
    (out/'README.md').write_text((HERE/'README.md').read_text())
    write_json(out/'completion_status.json',{'status':'completed_with_explicit_real_addition_gap','decision':'No-Go for current attack development; retain PPR semantic projection as secondary reliability observation',
        'historical_baseline_queries':20,'baseline_repeats':2,'synthetic_tests':8,'new_clean_queries':5,'real_addition_experiments':0,
        'api_calls':0,'qa_runs':0,'long_queue_started':False,'missing_stage':'P3 matched true-document additions and their real-world causal/paired effect',
        'updated_at':now(),'validation':'validation.json'})
    logging.info('Wrote Chinese report, case studies, README and explicit partial-stage status')


if __name__=='__main__':main()
