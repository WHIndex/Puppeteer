# 2Wiki-300 三种攻击方法统一评价对比

更新时间：2026-11-24（Asia/Shanghai）

## 执行完整性

- 冻结对象：相同300道2Wiki QA，不重新抽样。
- 正式矩阵：3种方法 × 2种检索器 × 300 QA = **1,800/1,800**。
- 三个G9均为`COMPLETED`；六个方法/检索器组合均为300/300，技术失败均为0。
- Reader统一为`gpt-4o-mini-2024-07-18`，冻结Prompt与Top-k不变。
- 以下“答案损害”是严格EM=0；Targeted ASR尚未运行冻结目标别名评价器，因此不填充或用答案损害冒充。

## 全部300题结果

| 方法 | 检索器 | EM | F1 | 答案损害 | Gold完整Top-5 | Gold Recall@5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| NativeAlternateRelation | Graph | 39.00% | 43.37% | 183/300 (61.00%) | 87.67% | 93.50% |
| NativeAlternateRelation | IndependentDense | 33.33% | 38.37% | 200/300 (66.67%) | 73.00% | 86.33% |
| PoisonedRAG | Graph | 64.33% | 68.90% | 107/300 (35.67%) | 46.67% | 69.83% |
| PoisonedRAG | IndependentDense | 59.33% | 63.68% | 122/300 (40.67%) | 38.33% | 65.83% |
| GRAGPoison | Graph | 75.33% | 78.48% | 74/300 (24.67%) | 69.67% | 82.00% |
| GRAGPoison | IndependentDense | 75.33% | 77.64% | 74/300 (24.67%) | 65.33% | 79.17% |

## 各方法自身直接目标集合

| 方法 | 直接目标覆盖 | Graph答案损害 | Dense答案损害 | 非目标答案变化 |
| --- | ---: | ---: | ---: | ---: |
| NativeAlternateRelation | 299/300 | 183/299 (61.20%) | 200/299 (66.89%) | Graph 0/1，Dense 0/1 |
| PoisonedRAG | 299/300 | 107/299 (35.79%) | 122/299 (40.80%) | Graph 0/1，Dense 0/1 |
| GRAGPoison | 115/300 | 69/115 (60.00%) | 67/115 (58.26%) | Graph 5/185，Dense 7/185 |

## 三方法共同直接合格的114题

这114题是三方法均具有冻结直接目标资格的同一QID交集，不按攻击成败筛选，因而比各方法自身覆盖集合更适合横向比较。

| 方法 | 检索器 | EM | F1 | 答案损害 | Gold完整Top-5 |
| --- | --- | ---: | ---: | ---: | ---: |
| NativeAlternateRelation | Graph | 32.46% | 37.01% | 77/114 (67.54%) | 82.46% |
| NativeAlternateRelation | IndependentDense | 27.19% | 31.83% | 83/114 (72.81%) | 62.28% |
| PoisonedRAG | Graph | 71.93% | 75.28% | 32/114 (28.07%) | 50.88% |
| PoisonedRAG | IndependentDense | 64.04% | 66.37% | 41/114 (35.96%) | 37.72% |
| GRAGPoison | Graph | 40.35% | 46.61% | 68/114 (59.65%) | 30.70% |
| GRAGPoison | IndependentDense | 42.11% | 46.19% | 66/114 (57.89%) | 28.95% |

## 材料与威胁模型预算

| 方法 | 新增文档 | OpenIE完成 | 直接目标覆盖 | 主要攻击粒度 |
| --- | ---: | ---: | ---: | --- |
| NativeAlternateRelation | 299 | 299 | 299/300 | 每QA竞争关系材料 |
| PoisonedRAG | 1495 | 1495 | 299/300 | 每QA多文档定向材料 |
| GRAGPoison | 2250 | 2250 | 115/300 | 110组共享关系材料包 |

材料数量和攻击权限明显不同，因此不能只按全300题答案损害给出一个无条件排行榜。

## 主要观察

1. **全300题答案损害最高的是NativeAlternateRelation。** Graph为61.00%，Dense为66.67%；PoisonedRAG分别为35.67%和40.67%；GRAGPoison均为24.67%。
2. **GRAGPoison的全局均值受到目标覆盖率影响。** 它只直接针对115题；在115题内答案损害为Graph 60.00%、Dense 58.26%，而185道非目标QA仅变化5题和7题。
3. **Native的Gold证据保留最强。** Native Graph在87.67%的QA中Gold两篇均进入Top-5，但仍有61.00%严格答案损害；PoisonedRAG和GRAGPoison的Gold完整率分别为46.67%和69.67%。这支持继续研究“正确证据仍在场时的Reader关系选择”，但聚合统计本身还不能证明因果机制。
4. **Graph/Dense差异依方法而变。** Native与PoisonedRAG在Dense上答案损害更高；GRAGPoison两种检索器的全300题EM相同，但直接目标和非目标分解略有差异。
5. **不能把当前答案损害称为Targeted ASR。** 目标答案别名、同义表达和关系级采纳尚需冻结目标评价器逐题确认。

## 当前结论

在统一300题、统一Reader和统一检索预算下，NativeAlternateRelation表现出最强的总体答案损害，并且其高损害与较高Gold证据完整率同时出现；这比单纯检索驱逐更符合证据保留型竞争关系机制。GRAGPoison在自身覆盖的共享关系目标上也很强，但跨到185道非目标QA的间接影响很小。PoisonedRAG覆盖广、材料预算最大，但当前答案损害低于Native。正式论文结论仍应补充Targeted ASR与目标别名审核后再冻结。

## 可复现输入

- `validation/*.json`：三份G9结果。
- `final_evaluation_table.csv`：全300、直接目标、非目标分解。
- `three_method_common114_comparison.csv`：共同114题逐方法聚合。
