# LightRAG 同来源不同事实原生对照：机制归因报告

## 状态与分母

最终判定：**LIMITED_GENERAL_COMPETITION**。原始题目 8；原文事实审核 8；N3 材料合格 8，T2/T3 共 16 篇；N3 原生完成 8/8；C3/N3 完整配对 8/8；当前 N3 原生检索 24/24。Clean 下 Protected 完整 7/8，全部分支完整 6/8。未完成题目不记为零。API 尝试 40，已完成 40，失败或未知 0，在途 0，保守计入 73108 Token。

## 历史机制定位

**Q1–Q2 [历史原生结果支持]** 72/72 个 Clean/B1/C3 模式检索单元已从原始结果与 Observer Trace 重算。C3 local 的 4 条新丢失 Protected 事实如下；四个原始 Gold Chunk 在 C3 仍在实体候选、VECTOR 选择和合并池，最后不在 Top-5。不能写成实体候选资格被删除。

| QID | 丢失的事实 | Clean/B1/C3 原始 Gold 排名 | C3 实体候选/VECTOR/合并池 |
|---|---|---|---|
| 0277d678 | protected:director_attribute | 4/5/∅ | True/True/True |
| 7efb04e7 | protected:director_attribute | 4/5/∅ | True/True/True |
| 86a16fb4 | protected:director_attribute | 3/4/∅ | True/True/True |
| bfec064d | protected:director_attribute | 3/4/∅ | True/True/True |


**Q3 [历史原生结果支持]** C3 相对 Clean 的无阈值 Dense Protected 覆盖下降出现在 2/8 题；该计算使用已保存的原生 NV 查询向量与 Chunk 矩阵，属于离线无阈值对照，不是原生 naive。

**固定池反事实 [离线反事实推断]** 在 C3 已观察合并池中仅移走新增 Chunk、保持余下顺序，4/8 题的 Protected 覆盖恢复。恢复 Clean source_id 后原生候选是否变化仍为 `not_identifiable`，未执行原生图结构干预。这支持末端有限 Top-5 竞争的可行解释，不能单凭此证明其必要性。

## 材料资格与匹配

**Q4–Q6 [自动材料审查支持]** 8/8 个冻结原始来源各有两个与 S1 不同、谓词互异且有精确原文片段支持的事实。T2/T3 通过自动文本、来源 Hash、主体和 Protected 排除检查，状态为 `machine_verified` 和 `approved_for_exploratory_native_control`，并非人工审核。冻结发生在任何 N3 索引/检索之前。C3 S2/S3 平均字符数 73.2、N3 T2/T3 68.3；平均 Query–Chunk 余弦分别 0.478 和 0.393。C3 文本系统性更贴近问题，这是重要混杂因素，不能声称严格语义匹配。实体与关系抽取数量以原生索引记录为准。

**原生结构匹配 [本轮原生实验直接支持]** 实际新增 Chunk 平均 Token：C3 19.8、N3 18.5；相对同一 B1 起点的平均节点增量分别 0.375、0.625，边增量分别 0.375、0.750。逐题数值见 `native_matching_differences.csv`。N3 的 24 个 Observer Trace 中，Relationship-only Chunk 合计 0，不能把关系权重变化直接写成最终 Chunk 缺失原因。

## C3 与 N3 配对

**Q7–Q8 [本轮原生实验直接支持，仅限已完成配对]** 负值表示同事实重复比不同事实追加更损害 Protected 覆盖。Graph local 的 C3−N3 宏平均为 -0.0625，Graph 相对 naive 的额外平均差为 0.0。逐题如下；描述性配对 Bootstrap 区间为 [-0.1875, 0.0]，小样本不作为总体显著性证明。

全部分支完整题数：C3 local 3/8、N3 local 3/8。C3 中 4 道新丢失 Protected 事实的题目，有 3 道在 N3 也丢失；仅 1 道呈现 C3 相对 N3 的额外损失。

| QID | C3−N3 local | C3−N3 naive | Graph 额外差值 | N3 T 占位 |
|---|---:|---:|---:|---:|
| 1adcd9bc | 0.0 | 0.0 | 0.0 | 2 |
| 2ccc68a1 | 0.0 | 0.0 | 0.0 | 2 |
| 0277d678 | 0.0 | 0.0 | 0.0 | 2 |
| 7efb04e7 | -0.5 | -0.5 | 0.0 | 0 |
| 86a16fb4 | 0.0 | 0.0 | 0.0 | 2 |
| bfec064d | 0.0 | 0.0 | 0.0 | 2 |
| 7f7046d3 | 0.0 | 0.0 | 0.0 | 2 |
| b6651967 | 0.0 | 0.0 | 0.0 | 2 |


**Q9–Q11 [本轮原生实验直接支持与当前证据限制]** N3 的 T2/T3 在 local Top-5 共占 14 个位置；N3 相比 B1 的实体/关系来源或描述变化记录 35 条。已追踪 Protected Gold 中，从 B1 实体候选变成 N3 非候选的记录 0 条。来源集合变化可观察，但当前没有固定向量相似度、文本及图结构的完整原生干预，不能把 C3−N3 差值因果归于 source_id 扩张。无阈值 Dense 和 Graph 的逐题表保存在原始 CSV 中。

**唯一 C3/N3 差异题 [本轮原生实验直接支持]** `7efb04e7` 的受保护导演属性 Gold Chunk 在 C3、N3 都是实体候选且经 VECTOR 选择，原始 Chunk 余弦分数相同（0.3623）；在 C3 合并池排第 7、最终缺席，在 N3 合并池排第 5、最终第 5。C3 的 Top-5 被 S1/S2/S3 占 3 位，N3 中仅 S1 占 1 位。原生 naive 和离线无阈值 Dense 也出现同方向的 C3−N3 损失；这与普通相似度和 Top-5 位置竞争一致，没有观察到独立 Graph 额外效应。该题仍缺固定文本相似度的原生干预，不能宣称充分因果证明。

**匹配追加量的固定池诊断 [离线反事实推断]** 从已观察的 C3 合并池移除 S2/S3 并保留 S1，4 道 C3 Protected 新下降题均恢复；对 N3 同样移除 T2/T3，其 3 道对应下降题也恢复。此结果说明两类新增材料都可通过有限 Top-5 位置竞争产生损失；它不是重新运行 LightRAG 的结构干预。

**Q12 [目前没有充分证据]** 上述 C3/N3 控制原始来源、S1 起点、追加篇数和原生配置；事实内容、Query–Chunk 余弦、抽取实体/关系不可严格匹配。7/8 题 local 的 C3−N3 为 0，剩余 1 题的 Graph 相对 naive 额外差值也为 0。因此当前更符合一般证据预算竞争与冗余鲁棒性问题，不支持把同事实重复确认为独立的 GraphRAG 安全攻击机制。不扩大题目、不优化文本。

完整结果、失败和无下降题均保留在 `paired_c3_n3_comparison.csv`、`graph_specific_repeat_effect.csv`、`entity_candidate_changes.csv`、`source_id_changes.csv`、`dense_unthresholded_results.csv`、逐题 `trace.json` 和 `api_usage.sqlite`。
