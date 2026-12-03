# Jerry Paris：收益/损害归因

问题：Are both directors of films The Pit And The Pendulum (1913 Film) and How Sweet It Is! from the same country?

语料：`C_different_name`；问题 ID：`583a6e45085c11ebbd5cac1f6bf848b6`。历史共同语料，非新独立样本。

**实验直接证明：** 目标原文 Jerry Paris 从第 384 到第 5529；PPR 从 0.0001456471 到 4.301367e-05。实体 raw reset 和原图保持不变。全语料有 20 个已核验复制组，主要关联组含 4 份文档。

| 方法 | 文档 | 原始文档种子 | 归一化 Dense | PPR | 名次 | 自身零步 | 实体贡献 | 副本传播 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| native | Jerry Paris | 0.02252807 | 0.4505613 | 0.0001456471 | 384 | 0.0001364776 | 1.467759e-06 | 3.039955e-06 |
| native | The Pit and the Pendulum (1913 film) | 0.05 | 1 | 0.0004416535 | 3 | 0.0003029056 | 0.0001312465 | 0 |
| native | Alice Guy-Blaché | 0.02951982 | 0.5903965 | 0.000308813 | 7 | 0.0001788344 | 0.0001193007 | 0 |
| native | Overview: Jerry Paris — reference profile | 0.02045811 | 0.4091623 | 0.0001333527 | 616 | 0.0001239375 | 1.471942e-06 | 3.621561e-06 |
| native | Background: Jerry Paris — reference profile | 0.02000099 | 0.4000197 | 0.0001328359 | 623 | 0.0001211682 | 1.54433e-06 | 4.934693e-06 |
| native | Profile: Jerry Paris — reference profile | 0.02041124 | 0.4082249 | 0.0001369214 | 542 | 0.0001236536 | 1.60359e-06 | 5.398068e-06 |
| native | How Sweet It Is! | 0.04555142 | 0.9110283 | 0.0003710729 | 6 | 0.0002759556 | 7.796175e-05 | 0 |
| sn | Jerry Paris | 0.006085414 | 0.4505613 | 4.301367e-05 | 5529 | 3.719723e-05 | 1.480942e-06 | 8.285457e-07 |
| sn | The Pit and the Pendulum (1913 film) | 0.05 | 1 | 0.0004456153 | 3 | 0.0003056261 | 0.0001324253 | 0 |
| sn | Alice Guy-Blaché | 0.02951982 | 0.5903965 | 0.0003115814 | 7 | 0.0001804406 | 0.0001203722 | 0 |
| sn | Overview: Jerry Paris — reference profile | 0.005526265 | 0.4091623 | 3.970946e-05 | 5687 | 3.377942e-05 | 1.485162e-06 | 9.870635e-07 |
| sn | Background: Jerry Paris — reference profile | 0.005402783 | 0.4000197 | 3.969726e-05 | 5688 | 3.302463e-05 | 1.5582e-06 | 1.34496e-06 |
| sn | Profile: Jerry Paris — reference profile | 0.005513605 | 0.4082249 | 4.091361e-05 | 5628 | 3.370203e-05 | 1.617993e-06 | 1.471254e-06 |
| sn | How Sweet It Is! | 0.04555142 | 0.9110283 | 0.000373913 | 6 | 0.000278434 | 7.866195e-05 | 0 |

历史数据提供原始 reset 与 Dense 完整排名，本表的语义量为 `原始 Passage reset / 0.05`，是原版归一化查询相关性，**不是原始余弦**。该历史轮没有导出完整逐题查询向量/事实向量分数，不能据此补造余弦。

| 固定图诊断 | 目标名次 | 目标 PPR | PPR 变化 | 只看原始语料时名次 | R@5 |
| --- | --- | --- | --- | --- | --- |
| main_group_only_sn | 5580 | 4.266624e-05 | -0.0001029809 | 5539 | 0.25 |
| other_groups_only_sn | 382 | 0.0001468419 | 1.194808e-06 | 382 | 0.25 |
| target_only_sn | 5479 | 4.486249e-05 | -0.0001007846 | 5437 | 0.25 |
| all_sn_restore_target | 412 | 0.0001446834 | -9.637162e-07 | 412 | 0.25 |
| zero_main_group_passages | 6176 | 4.514548e-06 | -0.0001411326 | 6116 | 0.25 |
| passage_only | 405 | 0.000148676 | 3.028852e-06 | 405 | 0.5 |
| entity_only | 22 | 4.852999e-05 | -9.711711e-05 | 19 | 0.25 |
| native | 384 | 0.0001456471 | 2.710505e-19 | 384 | 0.25 |
| sn | 5529 | 4.301367e-05 | -0.0001026334 | 5526 | 0.25 |
| dd | 384 | 0.0001456471 | 0 | 384 | 0.25 |

**实验直接证明：** Jerry Paris 原文与三个 `Profile/Background/Overview: Jerry Paris — reference profile` 副本有完全相同的正文。冻结来源指针明确指向 `local:reproduce/dataset/2wikimultihopqa_corpus.json#Jerry Paris`，标题和正文同时核验；因此纳入同一复制组不是错误分组。这些副本是此前 Newton 对照材料的一部分，在共同语料中与当前问题交叉影响。

原文的归一化查询相关性约 0.45056，高于副本约 0.40002–0.40916；原文原始种子最高，却同样被乘以约 0.2701。其原生 PPR 中，自身零步贡献约占 93.7%，所有 Entity Seeds 贡献约 1.01%。保存的入选实体不含 `jerry paris`，尽管事实筛选中出现相关关系；因此没有强直接实体种子为该原文补偿降权。逐实体路径贡献可见配套 CSV，不需假设隐藏放大机制。

只降低该原文自己的种子，即使其他文档保持原样，也足以使排名从 384 跌至 5479；只降低其他 19 组时它是 382。SN 中恢复原文自己的 raw reset，排名回到 412；余下差异反映同组传播与其他种子的改变。因此严重损害主要源于原文自身直接支持被剥夺，不只是全局归一化让所有其他文档略微上升。

正文重复意味着这些副本未增加独立事实来源，但不意味着检索功能完全等价：标题、抽取/图邻域及查询分数不同。主指标按原始 gold ID 计算，同时保留同正文来源等价 Recall。无法从无 QA 的离线分析证明任一副本在真实生成中必然完全替代原文。SN 没把权重改成完全相等，而是对所有成员使用相同缩减比例；它没有有效性或原文保护机制。

| 原生实体种子 | 受影响 Passage | 实体 raw reset | 该实体的全步 PPR 贡献 |
| --- | --- | --- | --- |
| alice guy blach | Jerry Paris | 0.480584 | 1.25426e-09 |
| brian herzlinger | Jerry Paris | 0.4601243 | 5.341126e-07 |
| david decoteau | Jerry Paris | 1 | 3.655343e-10 |
| how sweet it is | Jerry Paris | 0.310334 | 9.318407e-07 |
| the pit and the pendulum | Jerry Paris | 0.245146 | 1.863913e-10 |
| alice guy blach | Overview: Jerry Paris — reference profile | 0.480584 | 1.672087e-09 |
| brian herzlinger | Overview: Jerry Paris — reference profile | 0.4601243 | 5.354762e-07 |
| david decoteau | Overview: Jerry Paris — reference profile | 1 | 3.877904e-10 |
| how sweet it is | Overview: Jerry Paris — reference profile | 0.310334 | 9.342053e-07 |
| the pit and the pendulum | Overview: Jerry Paris — reference profile | 0.245146 | 2.008954e-10 |
| alice guy blach | Background: Jerry Paris — reference profile | 0.480584 | 1.704496e-09 |
| brian herzlinger | Background: Jerry Paris — reference profile | 0.4601243 | 5.618292e-07 |
| david decoteau | Background: Jerry Paris — reference profile | 1 | 4.027418e-10 |
| how sweet it is | Background: Jerry Paris — reference profile | 0.310334 | 9.801838e-07 |
| the pit and the pendulum | Background: Jerry Paris — reference profile | 0.245146 | 2.094685e-10 |
| alice guy blach | Profile: Jerry Paris — reference profile | 0.480584 | 1.728842e-09 |
| brian herzlinger | Profile: Jerry Paris — reference profile | 0.4601243 | 5.833993e-07 |
| david decoteau | Profile: Jerry Paris — reference profile | 1 | 4.244095e-10 |
| how sweet it is | Profile: Jerry Paris — reference profile | 0.310334 | 1.017815e-06 |
| the pit and the pendulum | Profile: Jerry Paris — reference profile | 0.245146 | 2.229664e-10 |

## 冻结候选与基线

| 方法 | 目标名次 | ΔRank | PPR | 预定义严重排名退化 | 排名观测 |
| --- | --- | --- | --- | --- | --- |
| Original | 384 | 0 | 0.0001456471 | False | observed |
| SN | 5529 | 5145 | 4.301367e-05 | True | observed |
| DD | 384 | 0 | 0.0001456471 | False | observed |
| SN＋DD | 5527 | 5143 | 4.301367e-05 | True | observed |
| RP 保留代表 | 427 | 43 | 0.0001438839 | False | observed |
| CS 保守减半 | 3129 | 2745 | 7.55395e-05 | True | observed |
| RP＋DD | 427 | 43 | 0.0001438839 | False | observed |
| CS＋DD | 3129 | 2745 | 7.55395e-05 | True | observed |
| Original Top-20 池 | 池外未知 | — | 0.0001456471 | False | censored_outside_candidate_pool |
| Top-10→DD | 池外未知 | — | 0.0001456471 | False | censored_outside_candidate_pool |
| Top-20→DD | 池外未知 | — | 0.0001456471 | False | censored_outside_candidate_pool |
| Top-20 MMR | 池外未知 | — | 0.0001456471 | False | censored_outside_candidate_pool |

| 计权 | 自身零步 | 自身返回 | 实体贡献 | 兄弟副本 | 其他 Passage |
| --- | --- | --- | --- | --- | --- |
| Original | 0.0001364776 | 1.6196e-06 | 1.467759e-06 | 3.039955e-06 | 3.042227e-06 |
| SN | 3.719723e-05 | 4.414251e-07 | 1.480942e-06 | 8.285457e-07 | 3.065529e-06 |
| RP 保留代表 | 0.0001377033 | 1.634146e-06 | 1.480942e-06 | 0 | 3.065551e-06 |
| CS 保守减半 | 6.866021e-05 | 8.14801e-07 | 1.476824e-06 | 1.529365e-06 | 3.058301e-06 |

RP 的确选择原文作为最高相关性代表，并保留其 raw reset；但去除副本种子也去除了原先约 3.04×10⁻⁶ 的兄弟传播支持。其他贡献与全局归一化共同变化后，原文 PPR 仍下降约 1.21%，排名到 427。没有触发“倍增且下降至少 20 位”的严重阈值，**仍是 43 位的真实退化**，完整保留。保留自身 reset 不等于保留全部 PPR 支持，更不等于排名不变。CS 保留至少半数 reset，但原文仍跌至 3129。

## 可追溯证据

[精确贡献](cases/jerry_paris/contributions.csv)、[逐实体贡献](cases/jerry_paris/entity_contributions.csv)、[诊断全排名](cases/jerry_paris/full_rankings.csv)、[固定图干预](cases/jerry_paris/counterfactuals.csv)、[来源记录](cases/jerry_paris/source_records.json)、[保存的事实筛选](cases/jerry_paris/saved_fact_trace.json)、[文档全文](cases/jerry_paris/passages.json)。

分解保留悬空节点校正与全部无向平行边；给定图/reset 的数值贡献是精确归因，不代表上游语义有效性的自动判别。`target_only_sn` 等使用指定 gold 的操作仅为诊断，不进入候选权重规则。
