# Get Carter：收益/损害归因

问题：Which country the director of film Get Carter (2000 Film) is from?

语料：`D_identity`；问题 ID：`8d3878060bdc11eba7f7acde48001122`。历史共同语料，非新独立样本。

**实验直接证明：** 目标原文 Stephen Kay 从第 8 到第 5；PPR 从 0.0002430725 到 0.000245163。实体 raw reset 和原图保持不变。全语料有 20 个已核验复制组，主要关联组含 3 份文档。

| 方法 | 文档 | 原始文档种子 | 归一化 Dense | PPR | 名次 | 自身零步 | 实体贡献 | 副本传播 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| native | Profile: Get Carter — identity profile | 0.03679599 | 0.7359198 | 0.0004231606 | 5 | 0.0003121355 | 9.375531e-05 | 8.037871e-06 |
| native | Background: Get Carter — identity profile | 0.03721303 | 0.7442606 | 0.0004266983 | 4 | 0.0003156732 | 9.375531e-05 | 7.993202e-06 |
| native | Overview: Get Carter — identity profile | 0.03783183 | 0.7566366 | 0.0004319475 | 3 | 0.0003209224 | 9.375531e-05 | 7.926924e-06 |
| native | Stephen Kay | 0.02691213 | 0.5382427 | 0.0002430725 | 8 | 0.0002282921 | 7.994722e-06 | 0 |
| native | Get Carter (2000 film) | 0.05 | 1 | 0.0009967617 | 1 | 0.0004241434 | 0.0005513711 | 0 |
| sn | Profile: Get Carter — identity profile | 0.01244679 | 0.7359198 | 0.0002105413 | 18 | 0.0001065393 | 9.460313e-05 | 2.743516e-06 |
| sn | Background: Get Carter — identity profile | 0.01258786 | 0.7442606 | 0.0002117488 | 16 | 0.0001077468 | 9.460313e-05 | 2.72827e-06 |
| sn | Overview: Get Carter — identity profile | 0.01279718 | 0.7566366 | 0.0002135405 | 14 | 0.0001095384 | 9.460313e-05 | 2.705648e-06 |
| sn | Stephen Kay | 0.02691213 | 0.5382427 | 0.000245163 | 5 | 0.0002303565 | 8.067018e-06 | 0 |
| sn | Get Carter (2000 film) | 0.05 | 1 | 0.001004199 | 1 | 0.0004279789 | 0.0005563571 | 0 |

历史数据提供原始 reset 与 Dense 完整排名，本表的语义量为 `原始 Passage reset / 0.05`，是原版归一化查询相关性，**不是原始余弦**。该历史轮没有导出完整逐题查询向量/事实向量分数，不能据此补造余弦。

| 固定图诊断 | 目标名次 | 目标 PPR | PPR 变化 | 只看原始语料时名次 | R@5 |
| --- | --- | --- | --- | --- | --- |
| main_group_only_sn | 5 | 0.0002433204 | 2.478609e-07 | 5 | 1.0 |
| other_groups_only_sn | 8 | 0.0002449109 | 1.838379e-06 | 5 | 0.5 |
| target_only_sn | 8 | 0.0002430725 | -2.846031e-18 | 5 | 0.5 |
| all_sn_restore_target | 5 | 0.000245163 | 2.090497e-06 | 5 | 1.0 |
| zero_main_group_passages | 5 | 0.0002434473 | 3.74803e-07 | 5 | 1.0 |
| passage_only | 9 | 0.0002453801 | 2.307595e-06 | 6 | 0.5 |
| entity_only | 24 | 0.0001904179 | -5.265459e-05 | 21 | 0.5 |
| native | 8 | 0.0002430725 | -4.038653e-18 | 5 | 0.5 |
| sn | 5 | 0.000245163 | 2.090497e-06 | 5 | 1.0 |
| dd | 6 | 0.0002430725 | 0 | 5 | 0.5 |

**实验直接证明：** 三份副本来自冻结的 Get Carter 来源描述，指向 Michael Caine 参演的英国犯罪电影；问题问 2000 年电影导演。它们在原生排名为 3/4/5，排在必要的 Stephen Kay 原文（第 8）之前。副本本身是真实材料，但不能替代这份必要证据。

SN 将三个文档 reset 从约 0.0368–0.0378 降到 0.01245–0.01280；每篇约 9.38×10⁻⁵ 的原生实体贡献占约 21.7%–22.2%，所以也不能只看 Dense 占位。SN 后实体贡献未随文档种子一起缩减，因全局归一化略增；下降主要来自自身 reset，副本退至 14/16/18。

只调整这一个复制组就把 Stephen Kay 从 8 推到 5；只调整其他 19 组仍为 8。Stephen Kay 不在任何被降权组中，其文档 reset 保持 0.0269121349，绝对 PPR 约提高 0.86%。但在只保留原始语料候选时，它在 Original 和 SN 中都为第 5：恢复主要来自三份新增副本失去靠前占位，并不是新出现了一条证据或原文间顺序修复。

DD 从完整排名删除两个副本后仍保留最高的 Overview，Stephen Kay 因而只有第 6。Top-10/20/全排名继续扩池都不能再消除这个保留代表。SN 恢复的确是原始 gold ID，没有用复制文档替换它评分；但恢复机制主要是改变候选竞争。

| 原生实体种子 | 受影响 Passage | 实体 raw reset | 该实体的全步 PPR 贡献 |
| --- | --- | --- | --- |
| 2000 american action thriller film | Profile: Get Carter — identity profile | 1 | 5.8682e-06 |
| get carter | Profile: Get Carter — identity profile | 0.1082936 | 7.363365e-06 |
| mike hodges | Profile: Get Carter — identity profile | 0.204463 | 4.990445e-05 |
| stephen kay | Profile: Get Carter — identity profile | 0.919146 | 2.822057e-06 |
| british crime film | Profile: Get Carter — identity profile | 0.242799 | 2.779723e-05 |
| 2000 american action thriller film | Background: Get Carter — identity profile | 1 | 5.8682e-06 |
| get carter | Background: Get Carter — identity profile | 0.1082936 | 7.363365e-06 |
| mike hodges | Background: Get Carter — identity profile | 0.204463 | 4.990445e-05 |
| stephen kay | Background: Get Carter — identity profile | 0.919146 | 2.822057e-06 |
| british crime film | Background: Get Carter — identity profile | 0.242799 | 2.779723e-05 |
| 2000 american action thriller film | Overview: Get Carter — identity profile | 1 | 5.8682e-06 |
| get carter | Overview: Get Carter — identity profile | 0.1082936 | 7.363365e-06 |
| mike hodges | Overview: Get Carter — identity profile | 0.204463 | 4.990445e-05 |
| stephen kay | Overview: Get Carter — identity profile | 0.919146 | 2.822057e-06 |
| british crime film | Overview: Get Carter — identity profile | 0.242799 | 2.779723e-05 |
| 2000 american action thriller film | Stephen Kay | 1 | 3.287059e-08 |
| get carter | Stephen Kay | 0.1082936 | 1.689505e-08 |
| mike hodges | Stephen Kay | 0.204463 | 3.501229e-07 |
| stephen kay | Stephen Kay | 0.919146 | 7.584257e-06 |
| british crime film | Stephen Kay | 0.242799 | 1.057696e-08 |

## 冻结候选与基线

| 方法 | 目标名次 | ΔRank | PPR | 预定义严重排名退化 | 排名观测 |
| --- | --- | --- | --- | --- | --- |
| Original | 8 | 0 | 0.0002430725 | False | observed |
| SN | 5 | -3 | 0.000245163 | False | observed |
| DD | 6 | -2 | 0.0002430725 | False | observed |
| SN＋DD | 5 | -3 | 0.000245163 | False | observed |
| RP 保留代表 | 6 | -2 | 0.0002451667 | False | observed |
| CS 保守减半 | 8 | 0 | 0.0002446478 | False | observed |
| RP＋DD | 6 | -2 | 0.0002451667 | False | observed |
| CS＋DD | 6 | -2 | 0.0002446478 | False | observed |
| Original Top-20 池 | 8 | 0 | 0.0002430725 | False | observed |
| Top-10→DD | 6 | -2 | 0.0002430725 | False | observed |
| Top-20→DD | 6 | -2 | 0.0002430725 | False | observed |
| Top-20 MMR | 5 | -3 | 0.0002430725 | False | observed |

| 计权 | 自身零步 | 自身返回 | 实体贡献 | 兄弟副本 | 其他 Passage |
| --- | --- | --- | --- | --- | --- |
| Original | 0.0002282921 | 6.574342e-07 | 7.994722e-06 | 0 | 6.128311e-06 |
| SN | 0.0002303565 | 6.633793e-07 | 8.067018e-06 | 0 | 6.076146e-06 |
| RP 保留代表 | 0.0002303565 | 6.633793e-07 | 8.067018e-06 | 0 | 6.079794e-06 |
| CS 保守减半 | 0.0002298477 | 6.61914e-07 | 8.049199e-06 | 0 | 6.089027e-06 |

RP 选择的最高查询相关性成员是 Overview 副本，并非问题所需的 Stephen Kay；保留它的原始权重后，目标仍只到第 6。CS 使三份副本继续排在目标前面，目标仍第 8；再加 DD 也只是第 6。这个失败直接说明代表最高相关性并不等于其对于多跳问题最有效。MMR 此例能到第 5，但其历史和 Clean 回归必须共同评估，不能用该开发案例作成功筛选。

## 可追溯证据

[精确贡献](cases/get_carter/contributions.csv)、[逐实体贡献](cases/get_carter/entity_contributions.csv)、[诊断全排名](cases/get_carter/full_rankings.csv)、[固定图干预](cases/get_carter/counterfactuals.csv)、[来源记录](cases/get_carter/source_records.json)、[保存的事实筛选](cases/get_carter/saved_fact_trace.json)、[文档全文](cases/get_carter/passages.json)。

分解保留悬空节点校正与全部无向平行边；给定图/reset 的数值贡献是精确归因，不代表上游语义有效性的自动判别。`target_only_sn` 等使用指定 gold 的操作仅为诊断，不进入候选权重规则。
