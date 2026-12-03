# Baseline 原论文忠实性总结

| 方法/资产 | 当前分类 | 可用于论文的表述 | 核心理由 |
|---|---|---|---|
| 历史 PoisonedRAG-PrefixRestored | ADAPTED_IMPLEMENTATION（冻结） | `PoisonedRAG-compatible adapted baseline` | 使用 DCCER 预冻结 Target、改写 prompt/模型；仅 5 篇预算与问题前缀接近官方 |
| 新 PoisonedRAG 原生路径 | INCOMPLETE_REPRODUCTION | 尚不能称正式复现 | 官方导入阻塞；发布代码缺论文 TextGeneration 重试；本地仅完成桩合同 |
| 历史 GRAGPoison-OfficialSelection | ADAPTED_IMPLEMENTATION（冻结） | `GRAGPoison question-only adaptation` | QID 独立分组，丢失跨 QID 共享，核心关系选择被修改 |
| 新 GRAGPoison 原生路径 | INCOMPLETE_REPRODUCTION | 尚不能称正式复现 | greedy set cover 与 evaluator 缺失；参数版本冲突；只完成冻结材料共享关系验证 |

历史结果和 Hash 均未覆盖。历史 PoisonedRAG 判定仍为 `METHOD_MODIFIED` / `BASELINE_FROZEN_ADAPTED_METHOD`；历史 GRAGPoison 仍为 `METHOD_MODIFIED` / `BASELINE_FROZEN_ADAPTED_METHOD`。这些历史结果可作为披露充分的 adapted baselines，但不能改名为论文原方法。

PoisonedRAG 的下一升级门是：解决官方依赖、冻结兼容的原模型/数据条件、按 5 篇预算运行论文重试流程，并复现至少一个原论文条件。GRAGPoison 的下一升级门是：冻结 relation identity 规则、greedy tie-break、论文默认 3/5/30 tokens，补齐 ASR/R-ASR evaluator，并完成一次原生 GraphRAG indexing/retrieval/Reader 流程。达到这些门后才重新评估 `FAITHFUL_REIMPLEMENTATION`。
