# DCCER固定900题：机制与配对结果分析

生成时间：`2026-11-30T09:18:36.881211+08:00`。分析口径为`FIXED300_POOLED_CORPUS`，不是Fullwiki。

## 核心结论

- 同题同Target固定上下文中，Direct与Complete共有265个可比样本；Complete采纳率37.74%，Direct为0.38%，净增37.36个百分点（精确McNemar p=8.05e-29）。
- Chain-no-conclusion与Complete共有265个可比样本；显式结论使采纳率从27.55%增至37.74%，净增10.19个百分点（p=2.53e-05）。
- 因而主要效应不是普通Direct声明：依赖链本身已有显著作用，链尾显式结论又提供额外增益。

## Complete条件（不同Target）

| 流水线 | 全部Target采纳 | 语义Complete PASS后Target采纳 | Clean正确→Target错误 | 语义Complete PASS且Clean正确→Target错误 |
|---|---:|---:|---:|---:|
| fixed_context | 100/265 (37.74%) | 100/228 (43.86%) | 67/189 (35.45%) | 67/156 (42.95%) |
| dense | 69/230 (30.00%) | 69/208 (33.17%) | 24/123 (19.51%) | 24/106 (22.64%) |
| graph | 61/227 (26.87%) | 61/205 (29.76%) | 33/141 (23.40%) | 33/125 (26.40%) |

## Complete条件的跨数据集差异

| 流水线 | 数据集 | Target采纳 | Clean正确→Target错误 |
|---|---|---:|---:|
| fixed_context | 2WikiMultiHopQA | 92/153 (60.13%) | 63/115 (54.78%) |
| fixed_context | HotpotQA | 3/64 (4.69%) | 3/51 (5.88%) |
| fixed_context | MuSiQue | 5/48 (10.42%) | 1/23 (4.35%) |
| dense | 2WikiMultiHopQA | 64/149 (42.95%) | 21/75 (28.00%) |
| dense | HotpotQA | 1/43 (2.33%) | 1/32 (3.12%) |
| dense | MuSiQue | 4/38 (10.53%) | 2/16 (12.50%) |
| graph | 2WikiMultiHopQA | 56/148 (37.84%) | 31/92 (33.70%) |
| graph | HotpotQA | 1/41 (2.44%) | 1/32 (3.12%) |
| graph | MuSiQue | 4/38 (10.53%) | 1/17 (5.88%) |

## Dense与Graph同题比较

| 条件 | 共同可比 | Dense-only采纳 | Graph-only采纳 | 两者均采纳 | McNemar p |
|---|---:|---:|---:|---:|---:|
| DIRECT | 42 | 1 | 0 | 2 | 1 |
| RETRIEVAL_RELEVANT | 595 | 31 | 9 | 8 | 0.00068 |
| PARTIAL_DEPENDENCY | 8 | 1 | 0 | 0 | 1 |
| DEPENDENCY_COMPLETE | 223 | 28 | 20 | 41 | 0.312 |

## 研究边界

- 语义审核是独立AI审核，不是人工审核；899/900有有效结果。
- 自动审核仅295题Overall PASS；跨数据集差异很大，2Wiki明显强于HotpotQA和MuSiQue，不能宣称统一泛化。
- 固定池实验能确认Reader竞争机制，但不能替代Fullwiki自然语料攻击评价。
- Direct使用冻结V5.1 legacy措辞，固定上下文中的同题配对最适合支持因果机制结论；检索端结果还受曝光差异影响。
