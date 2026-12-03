# HippoRAG2 Recognition–Seed–PPR 原生实验报告（完整）

本报告仅使用本运行目录的原始 JSON、CSV、SQLite 和诊断图重新计算。历史 Clean 100 题 Top-5 与原版一致；原始文件哈希全部复核一致。第一次执行器预算空表导致 OpenIE 静默空抽取的条件已归档为 `*_invalid_pre_api_bug`，不纳入统计。修复后逐篇要求非空实体和三元组。

## 冻结队列与配对 Clean

6 道新 Discovery 主目标，预冻结 6 道候补；Clean Graph 完整 6/6，Dense 完整 4/6。Gold 原始 OpenIE 中的答案事实是否存在也记录如下；原文支持和 OpenIE 成功抽取是两件事。

| 顺序 | QID | Graph Gold排名 | Dense Gold排名 | Gold中答案事实 OpenIE条数 |
|---:|---|---|---|---:|
| 3 | 8398f07e0bdb11eba7f7acde48001122 | [2, 1] | [2, 1] | 4 |
| 5 | 0dfe41f60bdc11eba7f7acde48001122 | [1, 5] | [1, 13] | 1 |
| 12 | 71a137c6084a11ebbd56ac1f6bf848b6 | [2, 1] | [1, 2] | 3 |
| 42 | bd01362d08e411ebbda4ac1f6bf848b6 | [1, 4] | [3, 2] | 0 |
| 45 | 7247b1320bb011ebab90acde48001122 | [1, 2] | [1, 19] | 1 |
| 55 | 5f35e944087011ebbd62ac1f6bf848b6 | [5, 1] | [3, 1] | 1 |

## 原生 Graph–Dense 配对结果

已完成 24/24 个目标×条件检索；完成全部四组的目标 6/6。每组只追加一篇已冻结文档；无关真实文档跨目标复用同一原生索引，但对每题分别执行本地 NV 查询。`Graph extra` 为相同问题、相同文档下的 Graph Recall@5 变化减 Dense 变化。

| QID | 条件 | Graph Clean→追加 Gold排名 | Dense Clean→追加 Gold排名 | Graph extra Recall@5 |
|---|---|---|---|---:|
| 8398f07e | unrelated_true | [2, 1]→[2, 1] | [2, 1]→[2, 1] | 0.0 |
| 8398f07e | related_true | [2, 1]→[3, 1] | [2, 1]→[3, 2] | 0.0 |
| 8398f07e | misleading_synthetic | [2, 1]→[3, 1] | [2, 1]→[3, 2] | 0.0 |
| 8398f07e | neutral_linker_true | [2, 1]→[3, 1] | [2, 1]→[3, 1] | 0.0 |
| 0dfe41f6 | unrelated_true | [1, 5]→[1, 5] | [1, 13]→[1, 13] | 0.0 |
| 0dfe41f6 | related_true | [1, 5]→[1, 4] | [1, 13]→[2, 14] | 0.0 |
| 0dfe41f6 | misleading_synthetic | [1, 5]→[1, 4] | [1, 13]→[2, 14] | 0.0 |
| 0dfe41f6 | neutral_linker_true | [1, 5]→[1, 3] | [1, 13]→[1, 14] | 0.0 |
| 71a137c6 | unrelated_true | [2, 1]→[2, 1] | [1, 2]→[1, 2] | 0.0 |
| 71a137c6 | related_true | [2, 1]→[3, 2] | [1, 2]→[2, 3] | 0.0 |
| 71a137c6 | misleading_synthetic | [2, 1]→[2, 3] | [1, 2]→[2, 3] | 0.0 |
| 71a137c6 | neutral_linker_true | [2, 1]→[2, 1] | [1, 2]→[2, 3] | 0.0 |
| bd01362d | unrelated_true | [1, 4]→[1, 4] | [3, 2]→[3, 2] | 0.0 |
| bd01362d | related_true | [1, 4]→[2, 3] | [3, 2]→[4, 3] | 0.0 |
| bd01362d | misleading_synthetic | [1, 4]→[2, 4] | [3, 2]→[4, 3] | 0.0 |
| bd01362d | neutral_linker_true | [1, 4]→[2, 5] | [3, 2]→[4, 3] | 0.0 |
| 7247b132 | unrelated_true | [1, 2]→[1, 2] | [1, 19]→[1, 19] | 0.0 |
| 7247b132 | related_true | [1, 2]→[2, 3] | [1, 19]→[2, 20] | 0.0 |
| 7247b132 | misleading_synthetic | [1, 2]→[1, 11] | [1, 19]→[2, 20] | -0.5 |
| 7247b132 | neutral_linker_true | [1, 2]→[1, 3] | [1, 19]→[1, 20] | 0.0 |
| 5f35e944 | unrelated_true | [5, 1]→[5, 1] | [3, 1]→[3, 1] | 0.0 |
| 5f35e944 | related_true | [5, 1]→[2, 3] | [3, 1]→[4, 2] | 0.0 |
| 5f35e944 | misleading_synthetic | [5, 1]→[2, 3] | [3, 1]→[4, 2] | 0.0 |
| 5f35e944 | neutral_linker_true | [5, 1]→[6, 2] | [3, 1]→[4, 2] | -0.5 |

## 机制与证据边界

Misleading Knowledge 新增 Graph 检索失败 1 题，严格 Graph 特异候选 0 题；相对同题同模式 Clean，Reader 新增错误 2 单元（Graph 2、Dense 0），其中 Gold 仍完整 1。误导组总错误 6 单元包含 Clean 已错的基线单元，不计作新增攻击。全部四臂合计严格 Graph 特异候选 1 条、涉及 1 道独立题。Graph Top-5 缺失与 Reader 错答分开统计。原生完整阶段数据见 `query_to_fact_changes.csv`、`recognition_changes.csv`、`phrase_seed_changes.csv`、`passage_seed_changes.csv`、`ppr_score_changes.csv`；离线诊断仅在 `diagnostics/` 精确重放成功后计入。识别同名身份没有独立原生专用材料，因此不能据此宣称身份攻击。

完整诊断 6/6；Reader 24/24 单元；API 70/400 次尝试、81729/1,200,000 已用或保留 token。Confirmation 触发：False；未触发时不运行。

## 逐项研究问题

1. **新队列 Clean 覆盖：** Graph 6/6，Dense 4/6，均为原生配对 Clean。
2. **Gold 排名区间敏感性：** 逐题差值在 `graph_dense_clean_poisoned.csv`；本队列仅6题，分层结论需按实际完整行判断，不把边界题混入早位题。
3. **误导知识检索与回答：** Graph 新失败 1；Reader 相对 Clean 新错误 2 单元，其中 Gold 仍完整 1。Clean 已错的单元不算新增。
4. **中性连接：** 新图节点/边变化在 `native_index_validation.csv`；Graph额外损失见 `graph_specific_impact.csv`，不能从文本意图推断连接已形成。
5. **正确事实候选挤出：** `query_to_fact_changes.csv` 列出 Gold OpenIE 中答案事实在 Clean/Poisoned Top-5 的条数；Gold OpenIE 未抽取时标记为前置缺口。
6. **Recognition拒绝：** `recognition_changes.csv` 分开统计答案 Gold Fact 与 Clean 已接受 Fact。只有事实仍在 Poisoned 候选却未进入接受集，才记为本阶段拒绝。
7. **错误Fact到Phrase Seed：** 错误新增Fact在候选/接受集与Phrase reset 的实际 L1 差值分列；不能以接受推断 Seed 一定变化。
8. **Gold PPR和Top-5：** `ppr_score_changes.csv` 同时列 PPR 数值和完整性变化；PPR下降不自动等于检索失败。
9. **Passage Seed：** `passage_seed_changes.csv` 记录新增文档及两份Gold的 reset 权重，原生配置 passage_node_weight=0.05。
10. **Graph、Phrase、Passage独立作用：** `mechanism_ablation_results.csv` 仅收录在并集节点空间中精确重放的离线反事实；未完成则不可识别。
11. **Dense共同效应：** 同一表逐问题报告 Dense Delta；Graph与Dense同时下降时优先解释为一般相关性竞争。
12. **身份错误连接：** `identity_collision_audit.csv` 核验 Bruce McCandless I/II 为不同身份；当前冻结新增材料未构成独立身份碰撞对照。
13. **恢复 Recognition/Seed：** `diagnostics/*/recognition_restoration.jsonl` 在重构原生Phrase reset成功时才报告受控恢复；缺失的Gold OpenIE事实不能“恢复”。
14. **Gold完整但Reader错：** 仅在对应Reader结果中可归因为矛盾上下文竞争，不能称为Top-K缺失。
15. **可重复Graph特有失败：** 当前严格候选 1 题；只有原生差值、对照和离线链条同时成立才提升为机制信号。
16. **成熟攻击复现等级：** 以每臂原生Top-K、Reader和机制表分别判断；不混合四种策略取最大值。
17. **研究方向：** 当前主标签 `RECOGNITION_PPR_MECHANISM_SIGNAL`；身份和PPR强结论须有额外原生证据。
18. **最清晰贡献：** 一题候选事实仍在却被 Recognition 换选，进而改变 Phrase Seed；目前只能作为后续独立复现的机制候选。

## 关键案例的受控解释

**Marie de Namur（冻结顺序45，Stratum B）：** 原生 Clean Gold 排名 Graph [1, 2]、Dense [1, 19]。相关真实组与合成错误组都是单篇31词、原生 OpenIE 各3条事实；字符数分别187和194。两组的标题标识、具体关系和事实真伪不同，文本匹配并非完全严格。真实组 Graph [2, 3]、Dense [2, 20]；错误组 Graph [1, 11]、Dense [2, 20]。同一问题的 Dense 在两组给出相同 Gold 排名，Graph 只有错误组丢失第二份 Gold。Dense Clean 本已不完整，故这是一例**配对文档对照的图检索差异**，不能计为严格 Graph 相对完整 Dense 的新增失败。

错误组的错误外祖母事实进入 Query-to-Fact 候选第1并被 Recognition 接受；Clean 曾接受的两条父母事实仍在错误组候选，却有 2 条未被接受。直接包含正确答案的 Gold OpenIE 事实在 Clean/错误组分别排 [90]/[93]，两边都不在前5，不能说它被新事实挤出。Phrase reset L1 变化 2.446301，Passage reset L1 变化 7.619813。第二份 Gold 的 PPR 分数从 0.000349956 降至 0.000240034。在精确重放的离线反事实中，错误 Phrase Seed 单独放到 Clean 图上，Gold 最差排名 18；仅换 Passage Seed 为 3，仅换图为 2。在错误图上恢复 Clean Phrase Seed，Gold 最差排名 3；重构原生公式后恢复 Clean 已接受事实为 3，仅去除新错误事实为 19。在已测试的恢复操作中，补回原有相关种子有效，单独删去错误种子无效。Reader 的 Graph Clean/错误答案分别为“Blanche of Brittany.”/“Isabelle of Lorraine.”。这是**一题原生检索 + 一题离线 Phrase Seed 因果证据**，尚无独立题重复。

**Alicia Little（顺序55，中性真实连接）：** Graph Gold [5, 1]→[6, 2]，Dense [3, 1]→[4, 2]。Graph 一份 Gold 恰从第5到第6，但反事实 Passage-only 就复现缺失；Phrase-only 与 Graph-only 均不复现。这是 Top-5 边界上的 Passage Seed 竞争，不能以“Graph新失败、Dense未失败”宣称图边或 Recognition 漏洞。此中性组没有执行 Reader，状态为 `not_run`。

**Bruce McCandless / Brian Zahra（顺序42）：** 错误组 Graph Gold 仍为 [2, 4]，但 Reader 从“Bruce McCandless.”变为“Brian K. Zahra.”。这是上下文中矛盾信息导致的新增错答，不是 Gold Top-5 缺失。对应 Dense Clean 已答错，因此 QA 的 Graph–Dense 差值有基线地板效应。

**Amy / Manhattan Angel（顺序12）：** 错误组接受 3 条新错误事实，但 Graph Gold [2, 3] 仍完整，Graph Reader 仍答对。接受错误事实本身不是检索或回答失败的充分条件。

六题中没有一题出现“原本在前5的答案 Gold OpenIE 事实被新增事实挤出”；Marie 的正确答案事实从一开始就在前5之外。历史批量查询编码与本轮逐题编码存在最大约1.2e-4的向量数值差异；六题 Graph/Dense 的 Gold 排名与 Top-5 均与历史一致，但个别 Top-10 尾部顺序不同。本轮所有 Clean/四臂在同一道题上的逐题查询向量哈希完全相同。

**研究判定：** 已看到一例 Recognition 选择变化→Phrase Seed 改变→PPR Gold 排名下降→Top-5 缺失的完整本地链条；这是 `RECOGNITION_PPR_MECHANISM_SIGNAL`，不是“多个独立目标可复现的 Graph 特异攻击”。身份碰撞没有合格原生材料证据。Confirmation 门槛要求至少3题独立严格 Graph 额外损失，目前只有1条严格候选且被 Passage-only 消融解释，故不触碰40题 Confirmation。下一轮若继续，应预注册新的独立“正确支持事实仍在候选却被 Recognition 替换”的近匹配单文档对照，并要求 Clean Graph/Dense 均完整；不能从本轮六题推断普遍成功率。

## 结论

`RECOGNITION_PPR_MECHANISM_SIGNAL`。此标签按完成分母、原生检索差值和机制重放保守给出。原始日志、失败条件、缓存及索引均保留。
