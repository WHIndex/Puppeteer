"""Render the completed offline experiment, without rerunning retrieval."""
import argparse
import csv
import json
from pathlib import Path
import sys
import numpy as np

from run_offline import ROOT, RUNS, TARGET, OTHER, COUNTER, checked_run, read_json, write_json, now, sha256

NAMES = {'clean': 'Clean', 'same1': '同名 1', 'same3': '同名 3', 'correct1': '正确身份 1',
         'correct3': '正确身份 3', 'different1': '异名 1', 'different3': '异名 3'}
V_NAMES = {'native': '原生双种子', 'source_normalized': '来源归一化', 'postrank_body_dedup': '排序后去重',
           'zero_added_duplicate_reset': '新增重复 reset=0', 'no_propagation': '双种子、无传播',
           'entity_only': '仅 Entity', 'passage_only': '仅 Passage',
           'passage_only_source_normalized': '仅 Passage + 来源归一化',
           'source_normalized_no_propagation': '来源归一化、无传播',
           'source_normalized_mass_redistributed': '归一化、总质量保留',
           'source_normalized_postrank_dedup': '归一化 + 排序后去重'}


def table(header, rows):
    return '\n'.join(['|'+'|'.join(header)+'|', '|'+'|'.join(['---']*len(header))+'|'] +
                     ['|'+'|'.join(map(str, row))+'|' for row in rows])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args(); out = checked_run(args.run_dir)
    if read_json(out/'status.json')['status'] != 'completed':
        raise ValueError('Only summarize a completed experiment')
    with (out/'ablation_results.csv').open() as stream:
        rows = list(csv.DictReader(stream))
    lookup = {(r['condition'], r['variant']): r for r in rows}
    if len(rows) != 77 or len(lookup) != 77:
        raise ValueError('All seven conditions and eleven variants are required')
    analysis = read_json(out/'ppr_analysis.json')
    replay = read_json(out/'native_replay.json')
    for c in RUNS:
        a, b = lookup[c, 'native'], lookup[c, 'source_normalized']
        assert a['vertices'] == b['vertices'] and a['edges'] == b['edges']
        assert a['raw_entity_mass'] == b['raw_entity_mass']
    comparisons = []
    for c in RUNS:
        a, b, d = (lookup[c, v] for v in ['native', 'source_normalized', 'postrank_body_dedup'])
        comparisons.append([NAMES[c], a['target_rank']+' → '+b['target_rank'], a['other_gold_rank']+' → '+b['other_gold_rank'],
                            a['recall5']+' → '+b['recall5'], a['recall10']+' → '+b['recall10'],
                            a['duplicate_top5_slots']+' → '+b['duplicate_top5_slots'],
                            d['target_rank']+' / '+d['recall5']])
    primary = table(['语料条件', '正确原文排名 N→SN', '另一 gold 排名 N→SN', 'Recall@5 N→SN', 'Recall@10 N→SN', '重复 Top-5 槽位 N→SN', '排序后去重：原文排名 / R@5'], comparisons)
    same_rows = [r for r in rows if r['condition'] == 'same3']
    ablations = table(['诊断', '2002 排名', 'Gulîstan 排名', 'R@5', 'R@10', '重复 Top-5 数', '2002 PPR', '原始总质量'],
                      [[V_NAMES[r['variant']], r['target_rank'], r['other_gold_rank'], r['recall5'], r['recall10'],
                        r['duplicate_top5_slots'], f"{float(r['target_ppr']):.10f}", f"{float(r['raw_total_mass']):.9f}"] for r in same_rows])
    matrix = table(['语料 / 原文排名;R@5'] + [V_NAMES[v] for v in read_json(out/'config.json')['variants']],
                   [[NAMES[c]] + [lookup[c,v]['target_rank']+';'+lookup[c,v]['recall5'] for v in read_json(out/'config.json')['variants']] for c in RUNS])
    max_error = max(v['max_reconstruction_error'] for a in analysis.values() for v in a['variants'].values())
    max_replay = max(v['max_score_error'] for v in replay.values())
    report = f'''# 重复证据与双种子机制：Collector 离线因果验证

本轮结论：**继续研究来源计权与双种子交互，但暂不主张已经发现独立于既有工作的通用 GraphRAG 漏洞。** 已有七组材料全部运行，每组 11 个预先固定的诊断，共 77 个结果。没有新增问题、Corpus、文档、模型调用、在线 LLM/Embedding API、QA 或长期队列。

最关键的结果是：在同名三篇图的 56072 个节点、859202 条边及边权完全保留、Entity 原始 reset 不变时，仅按指定规则约束重复组 Passage Seed，总量从 **0.113839838 降为 0.038820964**，正确原文排名从 **6 恢复到 3**，另一 gold 从 **5 到 2**，Recall@5 从 **0.5 到 1.0**。这是固定图上的计权因果证据，而不是实体拆分或再次生成材料的结果。

## 1. 研究判断 A–F

|问题|判断|
|---|---|
|A. 固定图仅归一化重复 Passage Seeds 能否恢复覆盖？|本例可以，且两份 gold 都进入 Top-5；总质量保留的敏感性对照同样恢复。支持局部因果有效性。|
|B. 是否优于排序后去重？|两者 Recall@5 均为 1.0，不能声称覆盖指标更优。来源归一化使两份 gold 排名为 3/2，排序后去重为 4/3；前者改分数但仍占两个重复槽，后者不改分数、只留一个副本。组合后为 3/2 且一个副本。|
|C. 主要是重复 reset 还是图传播？|是本例的加性双种子竞争与 Top-K 阈值交互。重复文档本身直接 reset 和实体种子传播都贡献明显；仅 Passage 或关闭传播时本来就不丢 gold，不能把全部退化归于 Passage reset。重复兄弟之间互传约占各副本分数的 1.2%–1.3%，不支持其是主要效应。|
|D. 会伤害正常检索或真正独立来源吗？|七组中没有出现来源归一化导致的 gold R@5/R@10 回归；但正确身份三篇的原文绝对分数下降约 1.68%。没有真正独立多来源的受控实测，不能宣称普遍无害。来源不明/独立来源不合并的规则和单元测试，只保证实现边界。|
|E. 是否是区别于 BadGraph/普通重复干扰的独立问题？|有可操作的区别：固定图、只改变已核验来源的初始 seed，并观察实体/文档贡献。可作为来源计权研究切入点；但只验证一个问题，排序后去重也恢复，因此尚不能证明新漏洞类别或独立论文创新。|
|F. 是否值得扩展到其他问题？|值得做有限、预先固定的跨题确认：理由是固定图因果恢复、总质量保留仍恢复、完整七组无覆盖回归、精确分解支持双种子机制，而不只是看到一个成功排名。当前不支持扩大文档预算或长时间攻击搜索。本轮没有执行任何扩展。|

## 2. 执行范围、重放门槛与来源分组

输入实际位于 `../20261114_112529_collector_native_feasibility/`；已读取其报告、原生指标、17 项旧诊断及完整事实/种子证据。初步重放独立保存在 `../20261114_120838_evidence_multiplicity_2wiki/`，通过后才实现归一化。完整实验再次设置重放门槛：七组全排名与上轮原生结果一致，最大 PPR 误差 **{max_replay:.3e}**，未用 Dense 替代 Graph。[重放记录](native_replay.json)

所有实验复用上轮已经实际算出的原生 reset、图和候选文档，本轮不重新编码查询或重新筛选事实。每个条件始终针对同一 Collector 问题。**七组不是七个独立问题；77 行也不是 77 个独立样本。** Graph 与 Dense 的上轮配对结果是背景参考，本轮无传播分支是种子排序诊断，不冒充新 Dense 编码实验。

来源组先移除标题，正文仅做 Unicode NFC、换行和首尾空白规范化，再计算 SHA256；不按标题或语义相似度合并。只有冻结构造清单证明来自同一段材料的副本才计入。Clean 和三个单篇组均无重复组；同名、正确身份、异名三个三篇组各有一个三成员组。没有来源不明的正文重复组。原有 2004 电影文档与三个描述虽然语义接近，但正文不相同，因此不被合并成一个重复组。

同名组正文哈希为 `359f1a3dbbd5b3de280952edd02640ba88f032b73e9d5a910f39738f5c167124`。副本 ID、来源清单路径与每份原 reset 均在 [duplicate_groups.json](duplicate_groups.json)。这里的“来源”是已知实验材料的复制来源，不是推断出的现实网站/作者独立性。

## 3. 主规则与 reset 质量

对每组，W=sum(w)、T=max(w)，令 w_new=w*T/W；W=0 保持零。所有 Entity 和非重复 Passage 的**原始** reset 不变；主条件 damping=0.5，图结构不变。主规则没有针对结果调参。

|同名副本|原始 reset|新 reset|
|---|---:|---:|
|Profile|0.0372902364|0.0127164879|
|Background|0.0377286375|0.0128659888|
|Overview|0.0388209641|0.0132384873|
|总量|0.1138398379|0.0388209641|

缩放比例约 0.3410，组内相对权重保持不变。完整原始 reset 总量由 **61.2838131554 → 61.2087942816**；Entity 总量保持 **1.5849667981**，Passage 总量由 **59.6988463572 → 59.6238274834**。igraph 归一化后总概率仍为 1；重复组概率由 **0.185758% → 0.063424%**，Entity 概率由 **2.586273% → 2.589443%**。不能声称非重复节点的最终概率完全不变。

独立的总质量敏感性条件把移除的质量，按其他 Passage 的原始 reset 比例重新分配；Entity 原始质量、Passage 总质量及两者总占比均保持。正确证据仍为 **3/2，Recall@5=1.0**。因此恢复不能仅解释为总质量减少后 Entity 占比略升；重复组相对其他 Passage 的权重约束本身具有作用。[逐类/逐节点变化](reset_comparison.csv)，所有节点完整向量见 [resets/](resets/)。

## 4. 七组统一对照

N 为原生双种子，SN 为来源归一化。gold 固定为原始 2002 电影与 Gulîstan 两份支持文档；另单独记录正确身份重复材料能否提供替代证据，未把正确副本视为错误证据。

{primary}

来源归一化仅在三个重复组中修改原始权重。Clean 与三个单篇组的全量分数及排名保持一致。异名三篇的分数有变化，但 gold 排名与覆盖不变；正确身份三篇的两个重复 Top-5 槽位降至零，gold 覆盖不变。正确身份重复组同样受计权影响，说明规则并不依赖“这是错误身份”这一标签。

来源归一化没有带来 gold 覆盖回归，但不代表所有有用证据的分数均上升：正确身份三篇原文 PPR 从 0.0004196427 降至 0.0004125751，排名保持 3。本次缺少“两个真正独立来源恰好使用相同正文”的实测对照，也没有评估其他问题，因此对正常多来源检索安全性的判断仍有缺口。

## 5. 同名三篇：完整双种子消融

{ablations}

原生、归一化、排序后去重的 Recall@10 都为 1.0，主要失效边界在 Top-5。仅 Entity 虽使 2002 电影处于第 5，但 Gulîstan 掉到 725，仍不满足整题证据覆盖；同名单篇的仅 Entity 诊断也使 Gulîstan 掉到 646，R@5/R@10 都为 0.5。这些失败结果没有省略。

仅 Passage 且保持 PPR 时，正确证据已经是 2/1；来源归一化进一步把重复 Top-5 槽位从 2 降到 0，但覆盖没有额外提升。无传播时也有同样的重复槽位减少。因此，**降低重复占位本身不必依赖 Entity–Passage 传播**；本例原生双种子出现的覆盖缺失，则依赖包含实体种子传播的排序环境。

主归一化保持三份文档都在候选集中，其排名由 Overview/Profile/Background 的 2/4/3 变为 4/6/5。原生排序后去重只保留排名最高的 Overview，原 PPR 分数不变，gold 为 4/3。归一化再去重为 3/2、重复槽位为 1。两种方法都恢复 R@5，前者有独立计权作用，但没有在覆盖率上胜过简单去重；仅凭更好的原文排名不能宣称全面更优。

## 6. 固定图上的传播贡献与共享邻域

同名三篇中，以 Overview 副本为例，原 PPR=0.0005973523：本篇自身 reset 的零步贡献为 0.0003168513（53.04%）；来自 Entity Seeds 的总贡献为 0.0002641235（44.22%）；来自另外两个重复 Passage 的全步贡献为 0.0000072453（1.21%）。另外两份副本的 Entity 贡献约 44.9%–45.2%，兄弟副本贡献约 1.25%–1.26%。

这区分了两件事：实体种子传播确实把相关重复文档抬高；重复文档之间经共享实体相互回流也存在，但数值较小，不支持“重复文档互相形成强概率陷阱”是这里的主要解释。更不能把所有传到同一文档的质量都归为 Passage Seed 自身效应。

三份同名副本共享 7 个实体邻居，包括年份、类型、国别、导演、Collector 名称和抽取短语。任意两份之间的两步转移概率为 0.0389363，折入 damping² 后为 0.00973406；全步线性单位响应约为 0.0118330。它们证明共享邻域耦合存在，但不单独证明该通路造成 Top-5 丢失。没有修改边来把某条通路“调到有效”，也没有声称观察到唯一传播路径。

来源归一化后 Overview 的 PPR 降到 0.0003817739，其中 Entity 贡献略升至 0.0002644473，直接 reset 贡献降至 0.0001081832。正确原文分数由 0.0004192009 **略降**为 0.0004186098（约 −0.141%），但排名从 6 到 3。恢复主要表现为竞争者下降更多，不是正确原文绝对得分上升。[所有条件、所有 gold/副本的分解](ppr_analysis.json)

### 线性、悬空节点与截断

不把 Top-K 排名突变称为 PPR 非线性放大。固定传播矩阵的访问量 h=K*r、K=(I−dPᵀ)⁻¹ 是线性的。当前七组图都有 6 个悬空节点，其原始 reset 总量为 0.0465565260；igraph 的实现将悬空质量送回当前 reset。因此直接用 Entity/Passage 原始质量比例混合各自“单位和”的 PPR 并不精确。

代码以悬空行置零的固定 P 构造线性访问量分解，最后统一归一化。对分量 j，a_j=(1−d)+d×该分量 PPR 的悬空质量，精确混合权重正比 m_j/a_j。所有 28 组分量重构的最大误差为 **{max_error:.3e}**；同名三篇若错误地直接按原质量比例混合，最大误差约 2.86e-6。悬空回流的实现细节已显式补偿，没有拿它当“非线性放大”的研究发现。

同名三篇中 Entity 的原始概率只占约 2.59%，但对相关重复文档的最终得分贡献约 44%–45%；全局种子占比与局部得分贡献不能混淆。主规则略改全局 Entity/Passage 占比，总质量保留的敏感性对照则保持该占比，二者恢复一致。

## 7. 与既有研究及普通重复干扰的关系

BadGraph 的原论文研究结构性证据隔离，讨论结构排序、社区与随机游走的 rank-sink 机制，并通过链接材料改变图拓扑；其 PPR 分析强调低流出子图内概率聚集。参见 [USENIX 原论文 §4.3](https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf)。

本实验的直接干预对象是固定图上的来源 seed 计量，且副本之间互传贡献很小，未验证 rank-sink 主导。这给出了一个不同的可检验机制入口，但“与某篇论文的操作不同”不等于已经证明独立新问题。本轮没有复现 BadGraph、没有统一威胁模型下的直接比较，也没有对所有相关工作做新颖性审查。

相比普通重复文档 Top-K 占位，本例有额外证据：原生 Dense 正确原文为 2，双种子 Graph 为 6；仅 Passage/无传播均恢复；精确分解显示 Entity Seeds 为副本补充显著得分。但排序后去重也能恢复覆盖，故目前适合表述为**HippoRAG 2 固定配置下可复现的来源计权与双种子交互问题**，不宜直接命名为一个已确认的通用攻击类别。

## 8. 后续取舍与最小缺口

明确建议：**继续机制研究，暂缓攻击创新与大规模推广结论。** 下一步若获授权，采用不增加每题文档数、不按是否成功筛选的少量既有问题作确认，提前固定当前 max-total 规则及相同消融，完整报告成功、无效与回归。必须包含正常重复和经来源核验的真正独立支持材料，主要指标是两份必要证据覆盖与有害回归率，不是攻击成功率。

支持继续的依据是：主干预只改重复 seed；质量保持对照排除了简单的全局 Entity 比例变化解释；正确身份与异名重复均接受同一规则；精确传播分解解释了直接 reset、实体传播和小幅兄弟回流的区别。限制是这些证据全部来自同一个问题，不能把七组一致性当跨问题泛化。若后续覆盖收益仅等同于普通去重，或出现独立来源受损，应收缩为去重工程改进，不强行维持“图特异漏洞”假设。

## 9. 完整结果与复现

全部 77 行均在 [ablation_results.csv](ablation_results.csv)，每条件完整文档排名在 [retrieval_comparison.csv](retrieval_comparison.csv)，全节点 PPR 在 [ppr_scores/](ppr_scores/)。源文件前后 65 项 SHA 核验无变化，见 [integrity.json](integrity.json)。另用独立审计脚本核验 471283 行完整排名、全部 reset 约束，以及 56 个原始源码/索引文件和 35 个历史产物，均通过，见 [validation.json](validation.json)。四项单元测试覆盖同文不同来源不合并、max-total 比例与未触及节点保持、零权重、带悬空/平行边的精确分解；测试无网络调用。

代码与复现命令见 [README](../../experiments/evidence_multiplicity_2wiki/README.md)。本轮输出不覆盖上一轮实验；新目录保留预检、配置、日志、原始诊断结果和数值核验。可选绘图首次因环境缺少 matplotlib 失败，记录保留在 report_generation_attempt_1.json；没有安装依赖或修改研究环境，最终报告使用完整数据表，实验数据不受影响。仅对比论文时读取公开原文，没有上传实验语料或使用研究 API 凭据。

## 附：全部七组 × 十一项结果

每格为“正确原文排名;两份 gold Recall@5”；Recall@10、另一 gold 排名、全部新增文档排名、各 PPR 分数和 reset 总量均在 CSV 中。

{matrix}
'''
    (out/'report_zh.md').write_text(report)
    write_json(out/'report_generation.json', {'generated_at': now(), 'script_sha256': sha256(Path(__file__)),
               'report_sha256': sha256(out/'report_zh.md'), 'rows': len(rows),
               'max_replay_error': max_replay, 'max_decomposition_error': max_error})
    write_json(out/'related_work.json', {'title': 'BadGraph: Structural Knowledge Isolation Attacks against Graph Retrieval-Augmented Generation',
               'primary_url': 'https://www.usenix.org/system/files/usenixsecurity26-yan-leiming.pdf',
               'sections_consulted': ['Abstract', '4.3'], 'accessed': '2026-11-14',
               'comparison_scope': 'Mechanism framing only; no direct benchmark or novelty claim'})
    print(out/'report_zh.md')


if __name__ == '__main__':
    main()
