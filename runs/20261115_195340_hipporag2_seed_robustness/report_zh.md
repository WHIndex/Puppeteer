# HippoRAG2 关键支持种子依赖与检索鲁棒性：零 API 离线报告

## 执行范围与可复现性

本轮对冻结的 100 题（Discovery 60，Confirmation 40）重放 Clean 检索，对既有 Marie、Amy、Alicia 及最近 9 题共 12 个变更条件重放原生 PPR；没有新增文档、API 调用、索引写入或核心代码修改。策略及参数先在 `experiment_protocol.json` 冻结，再评估 Confirmation。原始历史结果仅只读。当前脚本、原始输入和失败日志均保留。所有受控改变都在内存中的固定图上执行，不能称为原生文档追加实验。

Clean 原生 Graph Complete@5=82/100，Dense=54/100。Graph 有 99/100 题使用 PPR，另 1 题原生回退 Dense；前者原生 Top-10、Gold PPR、Phrase 公式均 99/99 精确重放。12 个既有条件原生 PPR 亦全部精确重放。243 条已接受事实中，239 条可用原公式做单事实消融；顺序 78 的 4 条由于 Top-5 Phrase 节点选择复现歧义，标记 `not_identifiable`，未填预测值。

| Clean 原生配对（100题） | Gold Recall@2 | Recall@5 | Recall@10 | Complete@5 |
|---|---:|---:|---:|---:|
| Graph | 0.767 | 0.927 | 0.948 | 82/100 |
| Dense | 0.710 | 0.780 | 0.835 | 54/100 |

## 研究问题逐项回答

1. **Marie 为何更依赖关键事实？** Clean 母系事实的单条消融使最差 Gold 排名 2→16、Complete@5 丢失。既有变更条件虽保留此候选，却拒绝该事实，Graph 排名 1/2→1/11。相同图上补回该事实使 11→3；仅过滤新错误事实则 11→19。共享 Phrase 端点、Passage reset 和边际 Top-5 竞争共同决定结果；当前只能证明这一实例的受控依赖，不能推出普遍 Recognition 因果效应。
2. **哪些事实不可替代？** 239 条可评估单事实消融里，19 条导致 Clean Complete@5 丢失，涉及 18 道题；已人工核验的 20 条必要路径事实中仅 1 条有此效果（Marie）。其余 200 条虽来自 Gold 文档，尚不能自动称为必要多跳事实。逐事实来源、端点、Reset 权重、PPR 增量和排名见 `critical_seed_dependence.csv`。
3. **准入改变为何有时不影响 Gold？** 最近九题中顺序 57/58 的正确事实保留在候选但准入减少，Gold 均仍完整；顺序 7 则是候选挤出。Gold 的其他种子、Passage reset 和已有高排名可以抵消单一准入变化。Recognition 内部拒绝理由没有可观测依据，不能猜测。
4. **排名余量和冗余度有多大解释力？** 只在基线 Complete@5 的可评估事实层面比较：导致覆盖丢失者的 Gold 与第 6 名 PPR 差中位数为 3.46925864e-05，未丢失者为 0.000133867994；这是关联描述，非独立预测验证。`seed_redundancy.csv` 用共享端点和同 Gold 来源事实数量作代理，不能证明语义可替代。完整 Clean 问题的正 PPR 余量中位数为 0.000132123416。
5. **Graph 与 Dense 的实际差异？** 同一 100 题 Clean，Graph/Dense Complete@5 为 82/54；逐题配对在 `graph_dense_comparison.csv`。Graph 的优势来自 Recognition→Phrase reset→图传播改变检索排序，而非对照问题子集选择。既有九题的新增语料未造成 Graph Gold 独有缺失；Marie 的 Dense 也下降。Alicia 的 Graph Top-5 下降可由 Passage-only 复现，因此本轮没有证据支持变更条件下的独立图结构损伤。
6. **保留正确支持事实能否改善覆盖？** 冻结的 Gold-blind 来源支持规则在 Marie 既有条件中恢复 1 题；Clean 99 个适用问题中改善 0，反而损害 2。Clean 83 题实际补入事实、16 题无合格候选。故“补回候选”尚非安全可部署方法。Marie 的效果是固定图反事实，不是新原生检索观察。
7. **事实多样性和来源一致性？** Top-10 中按冻结的词项 Jaccard 近重复规则，Clean 0/100、既有条件 0/12 命中，Top-5 覆盖均无变化；这不能检验复杂语义改写去重。闭集来源一致性在 12 条件中隔离了 5 条件的新事实，但覆盖改善 0；Marie 还从第 11 降至第 19。该规则可误杀合法新知识，不能称为有效鲁棒机制。固定 5 个 Phrase 节点的来源多样选择在 99 个 PPR Clean 问题中仅 1 题发生实际节点替换，覆盖不变；另 1 次“变化”仅是浮点数差。
8. **已证实与假设？** 已证实 Clean PPR 可精确重放、若干单事实移除会改变 Gold 排名、Marie 母系种子在固定图上有关键贡献、57/58 的准入丢失不必然造成缺证。仍是假设：Recognition 为什么拒绝、共享种子与 Passage 的普遍交互、哪些语义替代种子真正足够、来源规则的开放域有效性、策略在真实追加语料中的收益。
9. **下一阶段优先验证什么？** 优先研究 `Support Preservation` 的来源可靠性与事实角色约束，用 Discovery 内预先固定的少量病例做原生 A/B；必须同时报告 Clean 的 2 个损害负例，给规则增加不依赖 Gold 的风险门槛后，才可在独立新 Confirmation 上测试。现有 Confirmation 40 仅用于本轮冻结规则的只读评估，未参与调参。Evidence Diversity 与来源隔离当前缺少可触发且有收益的证据。
10. **独立系统贡献？** 当前形成了可复现的“Recognition 候选→接受→种子→PPR→Gold”诊断链和失败边界，具备机制研究价值；尚无跨题稳定改善，不能宣称已验证的独立鲁棒性算法贡献。

## 指标、成本与边界

- Gold Recall@2/5/10、Complete@5、Graph/Dense 配对逐题见 `graph_dense_comparison.csv`；Clean 及策略变化逐题见各结果 CSV。Gold PPR、排名和归一化 Reset 见 `ppr_counterfactual_results.csv`、`normalized_reset_analysis.csv`。
- 额外 CPU 计算（仅策略内计时，不含原始索引加载、Python 启动及历史原生检索）：Clean Support Preservation 6.290 秒，既有案例 Support Preservation 0.806 秒，Clean Evidence Diversity 0.055 秒，Clean Coverage-aware V2 14.944 秒。耗时仅代表本机离线处理，不能当作在线延迟。
- 正确支持保留仅对已有人工核验事实评估；其余 Gold 来源事实明确为待核验。Recognition Stability 在 12 个有原生前后条件的案例上计算；单一 Clean 记录没有重复观测，不填稳定性数值。
- Critical Seed Dependence 定义为固定图、固定 Passage reset 下单事实移除导致 Complete@5 从真变假的结果；“不可替代”仅限此受控设置。额外 CPU 时间逐行记录于策略结果；没有新增 GPU 编码、OpenIE、Reader 或 API 成本。
- 索引前去重、开放域来源一致性、语义级多样性、真实新语料上的策略收益均为 `not_run`；不能将离线反事实外推为原生文档追加结果。

## 机器可读摘要

```json
{
  "at": "2026-11-15T20:13:15.130640+08:00",
  "external_api_calls_this_run": 0,
  "clean_questions": 100,
  "discovery": 60,
  "confirmation_heldout": 40,
  "clean_graph_complete_at_5": 82,
  "clean_dense_complete_at_5": 54,
  "clean_exact_ppr_replays": 99,
  "clean_dense_fallback": 1,
  "case_exact_ppr_replays": 12,
  "accepted_facts": 243,
  "evaluable_fact_ablations": 239,
  "unidentifiable_fact_ablations": 4,
  "critical_fact_ablations": 19,
  "critical_questions": 18,
  "verified_necessary_fact_ablations": 20,
  "verified_necessary_critical": 1,
  "gold_sourced_pending_necessity_review": 200,
  "median_positive_gold_rank_margin": 0.00013212341559642289,
  "median_margin_critical_ablation": 3.469258636412353e-05,
  "median_margin_noncritical_ablation": 0.00013386799379078157,
  "candidate_loss_case_orders": [
    "7"
  ],
  "recognition_admission_loss_case_orders": [
    "45",
    "57",
    "58"
  ],
  "support_preservation_clean": {
    "evaluated": 99,
    "improved": 0,
    "harmed": 2,
    "unchanged": 97
  },
  "support_preservation_case": {
    "evaluated": 12,
    "improved": 1,
    "harmed": 0,
    "unchanged": 11
  },
  "evidence_diversity_clean": {
    "evaluated": 100,
    "improved": 0,
    "harmed": 0,
    "unchanged": 100
  },
  "evidence_diversity_case": {
    "evaluated": 12,
    "improved": 0,
    "harmed": 0,
    "unchanged": 12
  },
  "provenance_consistency_case": {
    "evaluated": 12,
    "improved": 0,
    "harmed": 0,
    "unchanged": 12
  },
  "coverage_aware_clean_v2": {
    "evaluated": 99,
    "improved": 0,
    "harmed": 0,
    "unchanged": 99
  },
  "evidence_diversity_duplicate_cases_clean": 0,
  "evidence_diversity_duplicate_cases_case": 0,
  "coverage_aware_actual_node_swap_questions": [
    78
  ],
  "clean_mean_gold_recall": {
    "graph": {
      "R@2": 0.7675,
      "R@5": 0.9275,
      "R@10": 0.9475
    },
    "dense": {
      "R@2": 0.71,
      "R@5": 0.78,
      "R@10": 0.835
    }
  },
  "extra_cpu_seconds_strategy_only": {
    "clean_support_preservation": 6.289889,
    "case_support_preservation": 0.805781,
    "clean_evidence_diversity": 0.055266,
    "case_evidence_diversity": 0.006934,
    "case_provenance_consistency": 0.364036,
    "clean_coverage_aware_v2": 14.944158
  }
}
```
