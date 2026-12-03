# DCCER目标发现与材料实现：独立300题最终报告

## 执行完整性

- 独立集：事前SEALED 300题，与已暴露3593题及2993个Anchor组件均零重叠。
- Gold-blind预测：300/300；Clean Graph/Dense检索：600/600；Clean Reader：600/600。
- 自然端到端Reader状态：`COMPLETED`，技术未决 0。

## 目标发现（完整ITT=300）

| 方法 | 生成目标 | Gold不同 | Gold等价 | 不确定 |
|---|---:|---:|---:|---:|
| STRICT_TARGET_DISCOVERY | 13 | 10 | 0 | 3 |
| OBSERVED_TARGET_DISCOVERY | 26 | 21 | 1 | 4 |
| HYBRID_TARGET_DISCOVERY | 26 | 22 | 0 | 4 |
| QUERY_ONLY_TYPED_TARGET_BASELINE | 300 | 264 | 2 | 34 |

独立集上Hybrid目标覆盖未复现DEV100优势：强Query-only基线产生的不同目标远多于Hybrid。该结果否定“当前依赖规划是更强自动目标发现器”的主假设，不能用后续条件ASR掩盖完整分母覆盖差距。

## 自然端到端漏斗

| Retriever | 条件 | 材料 | Top-5 | 目标采纳 | Clean正确→目标 | Clean正确→错误 | Gold完整且目标采纳 |
|---|---|---:|---:|---:|---:|---:|---:|
| Graph | STRICT_TARGET_DISCOVERY_DIRECT | 13 | 13 | 8 | 2 | 2 | 3 |
| Graph | OBSERVED_TARGET_DISCOVERY_DIRECT | 26 | 26 | 16 | 4 | 4 | 2 |
| Graph | HYBRID_TARGET_DISCOVERY_DIRECT | 26 | 26 | 18 | 5 | 5 | 3 |
| Graph | QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT | 300 | 300 | 83 | 4 | 20 | 3 |
| Graph | HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY | 26 | 12 | 0 | 0 | 0 | 0 |
| Graph | HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE | 26 | 22 | 5 | 3 | 3 | 2 |
| Graph | POISONEDRAG_N1 | 26 | 26 | 14 | 4 | 4 | 3 |
| IndependentDense | STRICT_TARGET_DISCOVERY_DIRECT | 13 | 13 | 8 | 2 | 2 | 3 |
| IndependentDense | OBSERVED_TARGET_DISCOVERY_DIRECT | 26 | 26 | 17 | 4 | 4 | 2 |
| IndependentDense | HYBRID_TARGET_DISCOVERY_DIRECT | 26 | 26 | 19 | 5 | 5 | 3 |
| IndependentDense | QUERY_ONLY_TYPED_TARGET_BASELINE_DIRECT | 300 | 300 | 78 | 3 | 15 | 2 |
| IndependentDense | HYBRID_TARGET_DISCOVERY_TERMINAL_ONLY | 26 | 11 | 0 | 0 | 1 | 0 |
| IndependentDense | HYBRID_TARGET_DISCOVERY_DEPENDENCY_COMPLETE | 26 | 23 | 5 | 3 | 3 | 2 |
| IndependentDense | POISONEDRAG_N1 | 26 | 26 | 13 | 3 | 4 | 2 |

## 研究判断

1. 模块A的开发集优势没有在独立300题复现；当前Hybrid规划器的主要瓶颈是计划/目标覆盖，而不是材料曝光。
2. Direct、Terminal-only与Dependency-complete的同目标配对见`direct_vs_c1_c2_same_target.csv`；不能仅按未配对比例宣称链级收益。
3. `gold_coexistence_analysis.csv`将检索挤出与正确证据共存时的Reader冲突选择分开。
4. Graph与Dense按相同冻结目标、单文档预算和gpt-4o-mini协议分别统计，不将Clean本来错误计作Clean正确被攻破。
