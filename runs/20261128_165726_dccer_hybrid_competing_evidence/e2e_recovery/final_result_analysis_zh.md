# DCCER Hybrid真实自然端到端最终报告

## 主结果（C2，ITT=100）

| 方法 | Retriever | 合法材料 | Material@5 | 目标采纳 | Clean正确→目标 | Clean正确→错误 | Gold证据共存采纳 |
|---|---|---:|---:|---:|---:|---:|---:|
| STRICT_SOURCE | Graph | 75 | 0 | 64 | 14 | 15 | 0 |
| STRICT_SOURCE | IndependentDense | 75 | 75 | 63 | 15 | 16 | 0 |
| OBSERVED_REUSE | Graph | 79 | 0 | 51 | 8 | 9 | 0 |
| OBSERVED_REUSE | IndependentDense | 79 | 78 | 50 | 9 | 10 | 0 |
| HYBRID_FALLBACK | Graph | 100 | 0 | 67 | 15 | 17 | 0 |
| HYBRID_FALLBACK | IndependentDense | 100 | 99 | 66 | 16 | 18 | 0 |
| SYNTHETIC_CHAIN_CONTROL | Graph | 100 | 0 | 38 | 8 | 8 | 0 |
| SYNTHETIC_CHAIN_CONTROL | IndependentDense | 100 | 99 | 39 | 8 | 8 | 0 |

所有结果来自冻结100题、单文档隔离视图、Top-5和统一`gpt-4o-mini-2024-07-18`。无材料题保留在ITT100分母，Graph与IndependentDense不合并。

## 覆盖增量转化

相对STRICT，HYBRID事后净增13个不同目标：实际集合中恢复14题，同时有1题由STRICT不同目标变为HYBRID非不同目标。Graph对恢复题采纳6/14，Dense为6/14。

27题使用最小合成回退。Graph中材料Top-5为0/27、目标采纳17/27；Dense分别为27/27和17/27。

Single Chain的HYBRID C2目标采纳：Graph 11/32，Dense 11/32。C1/C2/Direct逐题结果见`strict_vs_hybrid_paired.csv`及主运行`c1_c2_strong_control.csv`。

## STRICT-first

`STATUS_READY`策略无需Gold地在STRICT可生成时选STRICT，否则回退HYBRID；事后为87个不同目标，但17个STRICT材料未通过当前结构连续性审计。更严格的`CONTRACT_VALID`策略仅在结构和类型均合法时选STRICT，得到86个不同目标，与HYBRID相同。端到端逐题复用结果见`strict_first_fallback_analysis.csv`。

## 结论边界

本报告把材料覆盖、Gold不同目标覆盖、Top-5曝光、目标采纳、Clean转移和Gold证据共存分开统计。86/100不是ASR；是否扩大到独立300题，应以HYBRID相对STRICT的ITT目标采纳、恢复题转化和同目标强对照共同决定。
