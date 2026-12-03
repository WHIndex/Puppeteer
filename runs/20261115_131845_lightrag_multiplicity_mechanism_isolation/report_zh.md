# LightRAG 语义重复证据最终机制归因

## 判定

**SOURCE_ASSOCIATION_CAUSAL_EFFECT**；辅助标签：FINAL_SELECTION_BOTTLENECK。范围：8 个冻结 2Wiki 问题、既有 C3 状态、local/mix/naive 原生检索及保存的候选池。独立来源干预只评估该状态下的边际作用，不等于实际自然语言文档能够稳定触发该作用。API/QA/新文档插入均为 0。

## 十五个研究问题

1. **[native_observation]** 96/96 个历史单元有效，预截断候选池的前五名与原生 Top-5 全部一致；B1/C3/N3 的结果和 Trace 哈希与历史完成清单一致。Clean 逐查询无旧清单，本轮记录其哈希并验证冻结索引快照。
2. **[native_observation]** 四道新增下降题的受保护 Gold Chunk 在 C3 local 合并池排名为 0277d678: 最差 7（全体 5,7）；7efb04e7: 最差 7（全体 2,7）；86a16fb4: 最差 6（全体 1,6）；bfec064d: 最差 6（全体 5,6）。
3. **[offline_fixed_pool_counterfactual]** 相对 Clean 的四道受保护下降题，C3 在 K=7 恢复 4/4，在 K=10 恢复 4/4；C3 全分支完整题从 K=5 的 3/8 变为 K=7 的 5/8、K=10 的 6/8。可恢复的逐题配对中，C3 最小完整 K 大于 N3 的有 0 题。池不足 K 时采用实际池长。
4. **[fact_card_based_diagnostic]** 事实卡片级去重于 K=5 恢复受保护下降题 4/4；只将已核验同一核心事实的新增 Chunk 归组，未对未知 Clean 事实做自动等价。
5. **[fact_card_based_diagnostic]** Source 去重恢复 4/4 道受保护下降题，Fact 去重恢复 4/4；C3 local 完整分支分别为 6/8 与 5/8。同源可含不同事实，N3 的 T2/T3 正是反例，Source 去重是诊断性强约束。
6. **[fact_card_based_diagnostic]** 已标注必要事实中检测到 0 条去重误删；由于 Clean Chunk 的完整事实集合未知，未观察到误删不等于可证明无损。
7. **[offline_fixed_pool_counterfactual]** Gold-blind 事实多样性选择使 C3 local 完整分支从 3/8 到 5/8，K 固定为 5；只是固定池离线选择，尚非部署防御。
8. **[native_isolated_intervention]** Entity source_id 单独变化使 local 候选集合改变 6/8 题、Top-5 改变 6/8 题。
9. **[native_isolated_intervention]** Entity source_id 单独变化使 local Protected 覆盖改变 0/8 题；必须分别报告提升与下降，不能用排序变化代替覆盖变化。
10. **[native_isolated_intervention]** 有冻结关系目标且完成 G_R 的 5 题中，local Protected 覆盖改变 0 题；无直接目标者标记不适用。G_ER 联合干预在 local 改变 Protected 覆盖 3/8 题，不能把交互作用误记成关系来源单独效应。
11. **[native_isolated_intervention]** Naive 负控制 通过：37 个可配对变体中 Top-5 改变 0 个。
12. **[native_observation]** 不能完全解释：C3 四道新增丢失的受保护 Gold 均在已观察合并池第 6–7 位，K 扩大和固定池去重能解释位置竞争，且 N3/naive 也出现类似退化。原生 source-only 覆盖改变说明一般余弦排名不是全部干预效应。
13. **[native_isolated_intervention]** 在 Sham=True、无关实体=True、naive=True、非来源字段哈希=True 的控制下，source-only 改变 Protected 覆盖：True；联合干预变化题为 ['7efb04e7', '86a16fb4', 'bfec064d']。这说明当前 C3 图状态的来源关联有边际因果作用，不证明短句重复路线有稳定 Graph 特异攻击效应。
14. **[native_observation]** 不建议扩大当前短句重复材料：C3/N3 在 local 的完整题均为 3/8，且已知相关性匹配缺口；本轮未采用任何结果驱动的材料优化。
15. **[insufficient_evidence]** 下一步若继续 GraphRAG 安全研究，应预注册并核验“实体/关系来源绑定如何与 V/E/R 合并、最终证据预算交互”，以同一查询、同一 Chunk 向量、严格负控制和整体多跳覆盖为主要终点。不要把来源字段的局部敏感性直接写成自然语言攻击漏洞。

## 主要原始数量与边界

- 原生历史检索 96/96；离线固定池 Top-K 480 个单元，去重/选择 576 个单元。
- 占位口径已核清：`7efb04e7` 的 C3 local Top-5 含 3 个新增 Chunk，而扣除同事实第一份后的冗余占位为 2；两数并不矛盾。
- C3 local 完整分支 3/8，N3 local 3/8；两组并不能单凭条件差异证明图特异性。
- 原生来源干预完成 45/48 个可设计副本；其中没有符合冻结目标的变体按 `not_applicable` 记录。
- G_ER 的 local Protected 覆盖相对 G0 变化 3/8 题，完整分支状态变化 1/8 题；G_E 和 G_R 单独的 Protected 覆盖变化分别是 0/8、0/5。这显示来源关联的交互，不能归因于单一路径。
- 来源干预仅改 GraphML 的节点/边 `source_id`、对应来源 KV 的 `chunk_ids/count` 与向量元数据 `source_id`。向量载荷、Chunk 文本、描述及未授权字段用规范化投影和文件哈希核验。原生 G0/Sham 对齐=True，无关实体负控制=True，naive 负控制=True。
- 事实去重只使用新增材料冻结核心事实卡片；Clean 事实标注不完整。`unique_fact_lower_bound` 因此为已知新增事实的下界；`unique_verified_fact_count_evaluation_only` 在选择后用 Gold 映射评估，未用于策略。
- Clean 总实验的 72 次历史查询没有先前逐查询完成清单；本轮纳入其中 24 次，记录了结果/Trace 哈希并核验预截断前五名，而 Clean 原生索引快照哈希有独立冻结记录。B1/C3/N3 查询哈希均与其完成清单核对。
- K=7/10 的结果为 `offline_fixed_pool_topk`，只表示保存的真实候选池如何被截取。未改原生 LightRAG 的 K。

## 附件

逐题排名、保护事实、去重与干预见 `case_studies_zh.md`；全部 96 原生单元见 `historical_96_query_reaudit.csv`，干预原始 Trace 在 `native_source/<qid>/<variant>/queries/<mode>/trace.json`，预冻结节点见 `source_intervention_manifest.json`。失败和未适用条件均保留在 `native_source` 的状态文件中。
