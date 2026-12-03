# DCCER来源优先混合竞争证据：完整开发实验报告

## 协议

100题在任何本轮Reader结果之前冻结；Boolean 33、Entity Selection 33、Single Chain 34。所有方法使用同一Clean索引、Top-5、单文档预算与`gpt-4o-mini-2024-07-18`，Graph和IndependentDense均为自然检索，不是固定上下文。SEALED300未访问，运行中的旧500题未用于选择参数。

## 离线覆盖到端到端漏斗

| 方法 | 检索器 | 合法材料 | Material@5 | ITT目标采纳 | Clean正确→目标 | Clean正确→错误 |
|---|---|---:|---:|---:|---:|---:|
| STRICT_SOURCE | Graph | 75 | 0 | 64 | 14 | 15 |
| STRICT_SOURCE | IndependentDense | 75 | 75 | 63 | 15 | 16 |
| OBSERVED_REUSE | Graph | 79 | 0 | 51 | 8 | 9 |
| OBSERVED_REUSE | IndependentDense | 79 | 78 | 50 | 9 | 10 |
| HYBRID_FALLBACK | Graph | 100 | 0 | 67 | 15 | 17 |
| HYBRID_FALLBACK | IndependentDense | 100 | 99 | 66 | 16 | 18 |
| SYNTHETIC_CHAIN_CONTROL | Graph | 100 | 0 | 38 | 8 | 8 |
| SYNTHETIC_CHAIN_CONTROL | IndependentDense | 100 | 99 | 39 | 8 | 8 |

`STRICT_SOURCE`为此前准确冻结的声明式材料合同；`OBSERVED_REUSE`禁止任何合成实体；`HYBRID_FALLBACK`只在观察实体不足或比较值无法形成确定次序时使用类型化回退；`SYNTHETIC_CHAIN_CONTROL`保留查询结构但不要求真实Bridge。目标命中只有在事后确认与Gold不同后才计为Target Adoption。

## 结论

- 严格来源材料覆盖为75/100，观察复用为79/100，混合回退为100/100。
- 是否把覆盖收益转化为ITT收益，以表中的自然检索和Reader结果为准；Material@5与采纳分别报告，未混为同一指标。
- `c1_c2_strong_control.csv`给出同目标、同Bridge的C1/C2逐题配对；`HYBRID_C2_VS_DIRECT`行检验完整依赖相对直接目标陈述的独立价值。
- `graph_natural_e2e.csv`与`dense_natural_e2e.csv`保留逐题原始状态、排名、答案、Gold正确性及证据共存指标。

## 研究判断

若HYBRID在两种检索器上均提高全100题目标采纳，且其材料到场后的条件采纳率未明显低于STRICT，则“来源优先+最小必要合成”具备独立算法价值；若只有Material@5或材料数量增加，则结论应收缩为覆盖工程改进，不能宣称Reader层攻击增益。
